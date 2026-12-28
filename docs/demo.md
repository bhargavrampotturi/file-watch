# File Watch demo

[Project log](../README.md) · [Expected results](results.md)

Run from the repository root using Python 3.10+ on Linux. Use a local filesystem
supporting hard links. Only the standard library is needed for these checks.

```bash
python3 -m unittest -v tests.test_comparison tests.test_fim tests.test_integration
demo=$(mktemp -d)
folder="$demo/files"
mkdir -p "$folder/Documents/Reports" "$folder/logs"
printf abc > "$folder/Documents/notes.txt"
printf OK > "$folder/logs/system.log"
printf archive > "$folder/old.txt"
touch "$folder/empty.txt"
python3 -m sqlite_fim init "$folder" "$demo/sample.db"
python3 -m sqlite_fim compare "$folder" "$demo/sample.db"
printf abd > "$folder/Documents/notes.txt"
printf WARN > "$folder/logs/system.log"
touch "$folder/new.txt"
mkdir -p "$folder/logs/archive"
printf abc > "$folder/Documents/Reports/q.csv"
printf abc > "$folder/logs/archive/new.log"
rm -- "$folder/old.txt"
python3 -m sqlite_fim compare "$folder" "$demo/sample.db"
python3 -m sqlite_fim compare "$folder" "$demo/sample.db"
```

Expect four unchanged files initially. Both later checks show one unchanged,
two modified, one deleted and three added. Rename a baseline file to see the
old path deleted and the new path added. Use chmod 000 on empty.txt as a
normal user to test Unverified. Restore it with chmod 600.

## Workflow

```mermaid
flowchart TD
    A[Choose folder] --> B[Walk regular files]
    B --> C[Hash bytes and check metadata]
    C -->|init| D[Save metadata and approve hashes]
    D --> E[(SQLite)]
    E -->|Read active baseline| F[Match relative paths]
    C -->|compare| F
    F -->|Current only| G[Newly added]
    F -->|Both| H{Hashes match?}
    H -->|Yes| I[Unchanged]
    H -->|No| J[Modified]
    F -->|Baseline only| K{Absence confirmed?}
    K -->|Yes| L[Deleted]
    K -->|No| M[Unverified]
    C -->|Read error during comparison| M
```

- scanner.py walks the directory and skips symlinks and special files.
- hashing.py reads 64 KiB binary chunks. baseline.py checks file identity,
  size and timestamps around each read, then calls on_file for a stable result.
- sqlite_fim/__main__.py handles init and compare. Initialization calls record
  and approve, then publishes the closed SQLite file exclusively. A failure
  discards the staging database. Keep the reference outside the watched tree.
- sqlite_fim/schema.sql defines the file, hash and approval tables. The CLI
  also binds new databases to the absolute directory in monitor_root.
- sqlite_fim/fim_db.py joins active approvals to files by file_id. It compares
  relative paths first and digests only for shared paths. An unreadable file,
  failed parent scan or unconfirmed absence goes to Unverified.
- tests/test_comparison.py covers detection, repeatability and errors.

Exit 0 means a complete check even if changes exist. Exit 1 indicates an
incomplete check. Exit 2 indicates invalid input or an operational failure.
Use a trusted, quiet directory at initialization. A walk is not an atomic
snapshot. Protect the database independently and investigate detected changes.

## Check one feature at a time

Run these after the demo above. The JSON export is a separate exercise. The
directory comparison always reads the SQLite file.

```bash
python3 scanner.py "$folder"
python3 hashing.py "$folder/Documents/notes.txt"
sha256sum "$folder/Documents/notes.txt"
python3 demo_hashing.py
python3 baseline.py "$folder" "$demo/current.json"
```

To demonstrate a rename, move the empty file and compare again.

```bash
mv "$folder/empty.txt" "$folder/renamed.txt"
python3 -m sqlite_fim compare "$folder" "$demo/sample.db"
```

The old name joins old.txt under Deleted. The new name appears under Newly added
even though its empty content still has the same hash.
