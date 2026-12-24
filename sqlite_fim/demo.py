"""Run with python demo.py [new-output-directory]."""
import sqlite3
import sys
from pathlib import Path
if __package__:
    from .fim_db import FIMDatabase
else:
    from fim_db import FIMDatabase


def demo(root):
    root.mkdir(parents=True, exist_ok=False)
    folder = root / "samples"
    folder.mkdir()
    for name, content in [("config.ini", "mode=normal\n"), ("notes.txt", "Review log\n"),
                          ("roles.csv", "user,role\nBhargav,reader\n")]:
        (folder / name).write_bytes(content.encode())
    with FIMDatabase(root / "fim.db") as store:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                ids = store.scan(path, insert_only=True)
                bid = store.approve(*ids)
                print(f"INSERT  {path.name:12} file={ids[0]}  hash={ids[1]}  baseline={bid}")
        path = folder / "config.ini"
        old = store.get(path)
        path.write_bytes(b"mode=maintenance\n")
        store.scan(path)
        current = store.get(path)
        print(f"UPDATE  {path.name}   {old['file_size']} -> {current['file_size']} bytes")
        print("Original ", current["original_sha256"])
        print("Latest   ", current["sha256"])
        print()
        for row in store.files():
            print(f"{row['file_name']:14} {row['file_size']:3} bytes    {row['result']}")
        for check in ("integrity_check", "foreign_key_check"):
            result = [tuple(r) for r in store.db.execute("PRAGMA " + check)]
            print(check, result or "no violations")
            if result != ([("ok",)] if check == "integrity_check" else []):
                raise RuntimeError(check)
        with (root / "queries.txt").open("w", encoding="utf8") as out:
            for query in ["SELECT * FROM monitored_files ORDER BY file_id",
                          "SELECT * FROM file_hashes ORDER BY hash_id",
                          "SELECT * FROM baseline_records ORDER BY baseline_id",
                          "SELECT file_name,baseline_id,hash_id,result FROM integrity_report ORDER BY file_id"]:
                cursor = store.db.execute(query)
                print(query + ";", file=out)
                print(" | ".join(c[0] for c in cursor.description), file=out)
                for record in cursor:
                    print(" | ".join(map(str, record)), file=out)
                print(file=out)


if __name__ == "__main__":
    try:
        demo(Path(sys.argv[1] if len(sys.argv) > 1 else "run"))
    except (OSError, sqlite3.Error, ValueError) as error:
        sys.exit(f"Demo failed: {error}")
