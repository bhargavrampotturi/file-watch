"""Create a new approved SQLite baseline or compare a directory against one."""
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "compare"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    try:
        root = args.directory.expanduser().resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError(str(root))
        database = args.database.expanduser().resolve(strict=args.action == "compare")
        if root == database or root in database.parents:
            raise ValueError("Keep the database outside the monitored directory")
        if args.action == "init":
            initialize(database, root)
            return 0
        with FIMDatabase(database, readonly=True) as store:
            return report(store.compare(root), root)
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.exit(main())
