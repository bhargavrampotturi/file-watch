import argparse
import hashlib
from pathlib import Path


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Print SHA-256 for each file")
    parser.add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        for path in args.files:
            print(sha256(path), path)
    except OSError as exc:
        parser.error(str(exc))
