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
        if store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                            "AND name='monitor_root'").fetchone():
            row = store.db.execute("SELECT path FROM monitor_root").fetchone()
            if row:
                return Path(row[0])


def select_directory(name, database):
    if not name.strip():
        raise ValueError("Enter a directory path")
    root = Path(name).expanduser().resolve(strict=True)
    if root == database or root in database.parents:
        raise ValueError("Keep the database outside the monitored directory")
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
