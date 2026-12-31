"""Operations shared by the interactive menu and command line."""
from datetime import datetime, timezone
from pathlib import Path
import os

from baseline import scan_directory
from scanner import scan
from .fim_db import FIMDatabase


def prepare(database):
    database.parent.mkdir(parents=True, exist_ok=True)
    with FIMDatabase(database) as store:
        # Opening the store runs the idempotent schema, including event_log.
        for table in ("monitored_files", "file_hashes", "baseline_records", "event_log"):
            store.db.execute(f"SELECT 1 FROM {table} LIMIT 0")
        root = bound_root(store)
        if root is not None:
            validate_location(root, database)
        return root


def bound_root(store):
    """An empty approved directory still has a binding."""
    if store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                        "AND name='monitor_root'").fetchone():
        rows = store.db.execute("SELECT path FROM monitor_root").fetchmany(2)
        if len(rows) != 1 or not isinstance(rows[0][0], str) or not Path(rows[0][0]).is_absolute():
            raise ValueError("Invalid baseline root. Check the reference database.")
        return Path(rows[0][0])


def validate_location(root, database):
    """Recheck restored paths too, before the app can monitor its own writes."""
    if root.resolve() != root:
        raise ValueError("The original directory now resolves to a different location.")
    destination = database.resolve()
    if root == destination or root in destination.parents:
        raise ValueError("Keep the database outside the monitored directory")


def select_directory(name, database):
    if not name.strip():
        raise ValueError("Enter a directory path")
    root = Path(name).expanduser().resolve(strict=True)
    validate_location(root, database)
    with FIMDatabase(database, readonly=True) as store:
        approved = bound_root(store)
        if approved is not None and approved != root:
            raise ValueError(f"Baseline belongs to {approved}. Use a fresh --db for another folder.")
    errors = []
    count = sum(1 for _ in scan(root, lambda path, exc: errors.append((path, str(exc)))))
    if errors:
        raise OSError(f"Incomplete scan: {errors[0]}")
    print(f"Scanned {count} files under {root}")
    return root


def create_reference(store, root):
    """Commit the root and all approvals together, including for empty folders."""
    db = store.db
    initial = root.stat()
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS monitor_root(path TEXT PRIMARY KEY)")
        if any(db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
               for table in ("monitor_root", "monitored_files", "event_log")):
            raise ValueError("Reference already exists. Use a fresh --db for a new baseline.")
        db.execute("INSERT INTO monitor_root VALUES (?)", (str(root),))

        def save(path, info, digest):
            modified = datetime.fromtimestamp(info.st_mtime, timezone.utc)
            ids = store.record(path, info.st_size, modified, digest, insert_only=True,
                               in_transaction=True)
            store.approve(*ids, in_transaction=True)
            print(f"{str(path.relative_to(root))!r}  {info.st_size} bytes")
            print(f"  SHA-256  {digest}")

        snapshot = scan_directory(root, on_file=save)
        if snapshot["errors"]:
            raise OSError(f"Incomplete baseline: {snapshot['errors']}")
        if not os.path.samestat(root.stat(), initial):
            raise OSError("Directory changed during baseline creation")
    return len(snapshot["files"])


def history(store, display):
    found = False
    for row in store.events(None):
        found = True
        display(row)
    if not found:
        print("No events recorded.")
