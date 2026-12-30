"""Create, compare or watch an approved folder and review its SQLite events."""
import argparse
from pathlib import Path
import sqlite3
import sys

from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from baseline import scan_directory
from .fim_db import FIMDatabase


def initialize(database, root):
    root = Path(root).resolve(strict=True)
    if database.exists():
        raise FileExistsError(f"Reference already exists: {database}")
    # Publish only after all approvals succeed, without replacing another run.
    with TemporaryDirectory(dir=database.parent) as tmp:
        stage = Path(tmp) / "reference.db"
        with FIMDatabase(stage) as store:
            store.db.execute("CREATE TABLE monitor_root(path TEXT PRIMARY KEY)")
            store.db.execute("INSERT INTO monitor_root VALUES (?)", (str(root),))
            store.db.commit()

            def save(path, info, digest):
                modified = datetime.fromtimestamp(info.st_mtime, timezone.utc)
                ids = store.record(path, info.st_size, modified, digest, insert_only=True)
                store.approve(*ids)
                print(f"{str(path.relative_to(root))!r}  {info.st_size} bytes")
                print(f"  SHA-256  {digest}")

            snapshot = scan_directory(root, on_file=save)
            if snapshot["errors"]:
                raise OSError(f"Incomplete baseline: {snapshot['errors']}")
        database.hardlink_to(stage)
    print(f"Approved {len(snapshot['files'])} files under {root}")


def report(result, root):
    for category, entries in result.items():
        print(f"{category} ({len(entries)})")
        for path in sorted(entries):
            print(f"  {str(path.relative_to(root))!r}")
            if category == "Modified":
                old, new = entries[path]
                print(f"    Baseline  {old}\n    Current   {new}")
            elif category == "Unverified":
                print(f"    {entries[path]}")
    return int(bool(result["Unverified"]))


def print_event(row):
    print(f"#{row['event_id']}  {row['timestamp']}  {row['event_type']:<8} "
          f"{row['detection_status']}  {row['file_path']!r}", flush=True)
    if row["previous_path"]:
        print(f"    From {row['previous_path']!r}", flush=True)
    print(f"    Check     {row['detail']}", flush=True)
    if (row["baseline_sha256"] and row["current_sha256"]
            and row["current_sha256"] != row["baseline_sha256"]):
        print(f"    Approved  {row['baseline_sha256']}\n    Current   {row['current_sha256']}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for name, help_text in [("init", "approve a new reference"),
                            ("compare", "check all files once"),
                            ("watch", "monitor recursively until Ctrl+C")]:
        command = actions.add_parser(name, help=help_text)
        command.add_argument("directory", type=Path)
        command.add_argument("database", type=Path)
    history = actions.add_parser("events", help="read committed event history")
    history.add_argument("database", type=Path)
    history.add_argument("--limit", type=int, default=50, help="latest N rows (default 50)")
    args = parser.parse_args()
    try:
        database = args.database.expanduser().resolve(strict=args.action != "init")
        if args.action == "events":
            with FIMDatabase(database, readonly=True) as store:
                for row in store.events(args.limit):
                    print_event(row)
            return 0
        root = args.directory.expanduser().resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError(str(root))
        if root == database or root in database.parents:
            raise ValueError("Keep the database outside the monitored directory")
        if args.action == "init":
            initialize(database, root)
            return 0
        if args.action == "watch":
            from .watch import monitor
            # Check the root before applying the additive event_log migration.
            with FIMDatabase(database, readonly=True) as store:
                approved = store.reference(root)
            with FIMDatabase(database) as store:
                monitor(root, store, approved, print_event)
            return 0
        with FIMDatabase(database, readonly=True) as store:
            return report(store.compare(root), root)
    except ModuleNotFoundError as exc:
        if exc.name != "watchdog":
            raise
        parser.error("Install Watchdog with python -m pip install -r requirements.txt")
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
