"""Create a JSON reference for a directory of regular files."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import stat
import sys

from hashing import HashingError, sha256
from scanner import scan


def fingerprint(info):
    """Ignore access time because reading a file may update it."""
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def scan_directory(directory, hasher=sha256, *, on_file=None):
    """Collect absolute paths and hashes, retaining failures separately."""
    root = Path(directory).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(str(root))
    files, errors = {}, {}

    def report(path, exc):
        if Path(path) == root:
            raise exc
        errors[str(path)] = str(exc)

    for item in scan(root, report):
        path = Path(item.path)
        try:
            before = path.lstat()
            if not stat.S_ISREG(before.st_mode):
                raise OSError("File type changed during scan")
            digest = hasher(path)
            if fingerprint(before) != fingerprint(path.lstat()):
                raise OSError("File changed during scan")
            if on_file is not None:
                on_file(path, before, digest)
            files[item.path] = digest
        except (OSError, ValueError, HashingError) as exc:
            report(item.path, exc)

    return {
        "root": str(root),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "algorithm": "SHA-256",
        "complete": not errors,
        "files": files,
        "errors": errors,
    }


def create_baseline(directory, output):
    """Write a new reference outside the monitored tree."""
    root = Path(directory).expanduser().resolve(strict=True)
    target = Path(output).expanduser().absolute()
    destination = target.parent.resolve(strict=True) / target.name
    if destination == root or root in destination.parents:
        raise ValueError("Save the baseline outside the monitored directory")
    record = scan_directory(root)
    # Exclusive creation protects an existing reference from accidental replacement.
    with destination.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=2, sort_keys=True)
        stream.write("\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path, help="New JSON file outside the scan tree")
    args = parser.parse_args()
    try:
        record = create_baseline(args.directory, args.output)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    for path, digest in record["files"].items():
        print(f"{digest}  {path}")
    for path, error in record["errors"].items():
        print(f"Skipped {path}: {error}", file=sys.stderr)
    print(f"Saved {args.output} | {len(record['files'])} files | "
          f"{len(record['errors'])} errors")
    return 0 if record["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
