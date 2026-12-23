"""Stream SHA-256 digests for regular files, from Python or the command line."""

import argparse
import hashlib
import os
import stat
import sys
from pathlib import Path
from typing import Union

CHUNK_SIZE = 64 * 1024


class HashingError(Exception):
    """Unexpected hashing failure. The original exception is in __cause__."""


def sha256(path: Union[str, os.PathLike[str]]) -> str:
    """Return a lowercase hex digest, including for an empty file.

    Invalid inputs raise TypeError or ValueError. Filesystem exceptions retain
    their OSError subclass so callers can distinguish missing and denied files.
    """
    name = os.fspath(path)
    if not isinstance(name, str):
        raise TypeError("Expected a text path")
    if not name or "\x00" in name:
        raise ValueError("Path must be nonempty and contain no NUL characters")

    # Avoid opening special files such as named pipes that can block a scan.
    mode = os.stat(name).st_mode
    if stat.S_ISDIR(mode):
        raise IsADirectoryError(f"Expected a file, got directory {name!r}")
    if not stat.S_ISREG(mode):
        raise ValueError(f"Expected a regular file, got {name!r}")

    try:
        digest = hashlib.sha256()
        with Path(name).open("rb") as stream:
            while chunk := stream.read(CHUNK_SIZE):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        raise
    except Exception as exc:
        raise HashingError(f"Could not hash {name!r}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="Print SHA-256 for each file")
    parser.add_argument("files", nargs="+")
    status = 0
    for path in parser.parse_args().files:
        try:
            result = sha256(path)
        except (OSError, ValueError, TypeError, HashingError) as exc:
            print(f"{path!r}: {type(exc).__name__}: {exc}", file=sys.stderr)
            status = 1
        else:
            print(result, path)
    return status


if __name__ == "__main__":
    sys.exit(main())
