"""Read-only recursive file inventory. Requires Python 3.9+."""
import argparse
import errno
import mimetypes
import os
import stat
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class FileInfo:
    name: str
    path: str
    extension: str
    file_type: str
    size_bytes: int
    modified_utc: str


def describe(path):
    """Use one metadata lookup. Ignore links, directories and special files."""
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        return None
    # Infer type from the filename without opening potentially sensitive data.
    guess = getattr(mimetypes, "guess_file_type", mimetypes.guess_type)
    mime, encoding = guess(str(path), strict=False)
    kind = mime or "unknown"
    if encoding:
        kind += f" ({encoding})"
    modified = datetime.fromtimestamp(info.st_mtime, timezone.utc)
    return FileInfo(path.name, str(path), path.suffix, kind, info.st_size,
                    modified.isoformat().replace("+00:00", "Z"))


def scan(directory, on_error):
    """Yield records. Raise on invalid roots and report individual failures."""
    if not os.fspath(directory):
        raise ValueError("Empty directory path")
    root = Path(directory).expanduser().absolute()
    if not stat.S_ISDIR(root.stat().st_mode):
        raise NotADirectoryError(errno.ENOTDIR, "Not a directory", str(root))

    def walk_error(exc):
        on_error(exc.filename or str(root), exc)

    # Sorting in place controls the order in which os.walk visits children.
    for folder, dirs, names in os.walk(root, onerror=walk_error, followlinks=False):
        dirs.sort()
        for name in sorted(names):
            path = Path(folder) / name
            try:
                record = describe(path)
            except (OSError, ValueError, OverflowError) as exc:
                on_error(str(path), exc)
                continue
            if record is not None:
                yield record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", help="Folder to inventory")
    args = parser.parse_args()
    count = errors = 0

    def warn(path, exc):
        nonlocal errors
        errors += 1
        reason = getattr(exc, "strerror", None) or str(exc)
        print(f"Skipped {path!r} | {reason}", file=sys.stderr)

    try:
        for item in scan(args.directory, warn):
            print(f"{item.path!r}\n  {item.name!r} | {item.extension or '-'} | "
                  f"{item.file_type} | {item.size_bytes} B | {item.modified_utc}")
            count += 1
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Scan failed | {exc}", file=sys.stderr)
        return 2
    print(f"Files found = {count} | Errors = {errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
