"""Demonstrate a baseline, a one-bit edit, and unsuccessful scans."""

from pathlib import Path
from tempfile import TemporaryDirectory

from hashing import HashingError, sha256


def scan(path: str | Path, baseline: str) -> None:
    """Report the scan outcome without changing the trusted baseline."""
    try:
        current = sha256(path)
    except (OSError, TypeError, ValueError, HashingError) as exc:
        print(f"SCAN FAILED  {type(exc).__name__}")
        return
    status = "UNCHANGED" if current == baseline else "CHANGED"
    print(f"{status:12} {current}")


def main() -> None:
    with TemporaryDirectory() as folder:
        sample = Path(folder) / "sample.txt"
        sample.write_bytes(b"abc")
        baseline = sha256(sample)
        print(f"BASELINE     {baseline}")
        scan(sample, baseline)
        sample.write_bytes(b"abb")  # ASCII c and b differ by one bit.
        scan(sample, baseline)
        sample.write_bytes(b"")
        print(f"EMPTY        {sha256(sample)}")
        sample.unlink()
        scan(sample, baseline)
        scan("", baseline)
        scan(folder, baseline)


if __name__ == "__main__":
    main()
