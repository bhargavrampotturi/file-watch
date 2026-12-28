# File integrity monitoring with SQLite
Bhargav • 24 December 2026

## Reproduce the run

Run this storage exercise from the project root with Python 3.10+. For normal directory monitoring use the [main instructions](../README.md).

```sh
python3 -m unittest -v tests.test_fim tests.test_integration
python3 -m sqlite_fim.demo sqlite_fim/run
```

Choose a new output directory for each demo. The script refuses to overwrite an existing directory. It creates three files, hashes their bytes, approves each initial observation, edits config.ini from mode=normal to mode=maintenance, and rescans it. The bundled example/fim.db uses example paths under /demo/samples. Use the newly generated sqlite_fim/run/fim.db for paths on your machine.

| File | Latest bytes | Approved hash ID | Latest hash ID | Result |
| --- | ---: | ---: | ---: | --- |
| config.ini | 17 | 1 | 4 | CHANGED |
| notes.txt | 11 | 2 | 2 | MATCH |
| roles.csv | 25 | 3 | 3 | MATCH |

See example/queries.txt for SQL and complete rows. The [archived captures](../docs/evidence/) render the captured terminal screen buffers for the demo and tests. Matching text logs are included.

## Storage and relationships

SQLite keeps a local monitor's records in one file and needs no database server. Transactions let the scanner update metadata and append a hash together. SQLite serializes writers, so keep hashing outside the write transaction and sequence observations for each path.

| Table | Key and relationship | Purpose |
| --- | --- | --- |
| monitored_files | file_id primary key, unique file_path | Current name, resolved absolute path, bytes, final suffix including dot (empty if none), and modification time |
| file_hashes | hash_id primary key, many observations per file_id | 64 lowercase hexadecimal SHA-256 characters and calculation time. Identical readings are valid scan history. |
| baseline_records | baseline_id primary key, many versions per file_id | Creation time, active or retired status, source hash_id and original digest. A composite foreign key verifies all three values against the same observation. |

A partial unique index permits one active baseline per file. A trigger restricts baseline updates to retirement. All module timestamps are timezone-aware UTC ISO strings. The module enables foreign keys on each connection. External writers must also enable PRAGMA foreign_keys=ON. See schema.sql for all constraints.

## Integrating a scanner

Keep the database outside the monitored tree. Use the following imports from the repository root. See [test_integration.py](../tests/test_integration.py) for a working example with scanner.scan and baseline.scan_directory. Feed regular files into scan, or pass an existing hashing module's hex digest and matching metadata to record. The latter trusts its caller to provide a consistent snapshot. Both return (file_id, hash_id). Use insert_only=True to reject an existing path. Paths resolve symlinks and use host case normalization. A rename creates a new path identity.

```python
from sqlite_fim.fim_db import FIMDatabase

def save_observation(path, byte_count, modified_utc, digest_hex, calculated_utc):
    with FIMDatabase("monitor.db") as db:
        fid, hid = db.record(path, byte_count, modified_utc, digest_hex, calculated_utc)
        return fid, hid, db.get(path)["result"]

def approve_reviewed(file_id, hash_id, replace=False):
    with FIMDatabase("monitor.db") as db:
        return db.approve(file_id, hash_id, replace=replace)
```

Call approve_reviewed only after verifying the observation is trusted. Approval rejects stale or unrelated hash IDs. Explicit replacement retires the previous baseline and inserts its successor atomically. Routine scans never approve changes. Use baseline(file_id) for the active row or None, history(file_id) for all hashes, and files() for the current report.

```sql
SELECT file_path, original_sha256, sha256, result
FROM integrity_report WHERE file_path = ?;
```

Bind the normalized path or call get(path). The view compares the most recently inserted observation (highest hash_id) with the active baseline. UNBASELINED requires review. CHANGED means the bytes differed at the last scan. Rescan before relying on a result. Missing files raise OSError and leave the last observation intact. A directory scanner must separately report vanished paths.

Failed writes roll back and propagate sqlite3.IntegrityError for constraints or sqlite3.OperationalError for issues such as locks. Catch sqlite3.Error at the application boundary, ValueError for invalid inputs or stale approval, and OSError for file access. See demo.py and [test_fim.py](../tests/test_fim.py) for examples. Restrict write access to the database and retain independent trusted backups. Anyone able to rewrite the database could alter the evidence.

## How the records fit together

```mermaid
erDiagram
    monitored_files ||--o{ file_hashes : has
    monitored_files ||--o{ baseline_records : owns
    file_hashes ||--o| baseline_records : supplies
```

The directory CLI stores the chosen root in a one-row monitor_root table.
For each check it opens the database read-only and retrieves the reference with this query.

```sql
SELECT f.file_path, b.original_sha256
FROM monitored_files AS f
JOIN baseline_records AS b ON b.file_id = f.file_id
WHERE b.status = 'active';
```

The CLI compares those values with a fresh scan in memory. The integrity_report
view used in the storage exercise only knows the latest **saved** observation.
A normal directory comparison never appends observations or approves changes.
