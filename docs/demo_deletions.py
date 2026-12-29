"""Run the six deletion checks in a disposable directory on Linux."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

PROJECT = Path(__file__).resolve().parents[1]


def heading(text):
    if sys.stdout.isatty() and "NO_COLOR" not in os.environ:
        text = f"\033[1;36m{text}\033[0m"
    print(text)


def run_demo(base):
    root = base / "files"
    database = base / "ref.db"
    files = ("docs/notes.txt", "docs/reports/q4.csv", "logs/app.log", "status.txt")
    notes, csv, log, status = files
    for name in files:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"abc")

    def cli(action, expected_code=0):
        result = subprocess.run(
            [sys.executable, "-m", "sqlite_fim", action, root, database],
            cwd=PROJECT, capture_output=True, text=True,
        )
        if result.returncode != expected_code:
            raise RuntimeError(result.stderr or result.stdout)
        return result.stdout

    heading("01  Create the SQLite baseline")
    summary = cli("init").splitlines()[-1]
    print(summary)
    if summary != f"Approved 4 files under {root}":
        raise AssertionError(summary)
    original = database.read_bytes()

    def check(title, deleted=(), added=(), uncertain=()):
        print()
        heading(title)
        output = cli("compare", 1 if uncertain else 0)
        print(output, end="")
        expected = {
            "Unchanged": set(files) - set(deleted) - set(uncertain),
            "Modified": (), "Deleted": deleted, "Newly added": added,
            "Unverified": uncertain,
        }
        # Keep category headers and paths, dropping only indented error details.
        lines = [line for line in output.splitlines() if not line.startswith("    ")]
        wanted = []
        for category, paths in expected.items():
            wanted.append(f"{category} ({len(paths)})")
            wanted.extend(f"  {name!r}" for name in sorted(paths))
        if lines != wanted:
            raise AssertionError(f"Expected {wanted!r}, got {lines!r}")
        if database.read_bytes() != original:
            raise AssertionError("Baseline database changed")

    check("02  Compare without changes")
    (root / csv).unlink()
    check("03  Remove q4.csv", deleted=(csv,))
    (root / log).unlink()
    check("04  Also remove app.log", deleted=(csv, log))

    for name in (csv, log):
        (root / name).write_bytes(b"abc")
    (root / status).rename(root / "ready.txt")
    check("05  Restore both files and rename status.txt", deleted=(status,), added=("ready.txt",))
    (root / "ready.txt").rename(root / status)

    folder = root / "docs"
    mode = folder.stat().st_mode
    try:
        folder.chmod(0)
        check("06  Restore status.txt and deny access to docs/",
              uncertain=("docs", notes, csv))
    finally:
        folder.chmod(mode)
    print()
    heading("PASS  All six checks passed. Database unchanged byte for byte.")


if __name__ == "__main__":
    if os.name != "posix" or os.geteuid() == 0:
        sys.exit("Run as a regular Linux user. Root can bypass directory permissions.")
    with TemporaryDirectory() as tmp:
        run_demo(Path(tmp).resolve())
