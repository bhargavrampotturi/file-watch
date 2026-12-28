# Test results · 28 December 2026

All 47 automated tests passed on Linux, including the Watchdog event demo.
[Full test log](evidence/unit-tests.txt) · [Command output](evidence/comparison.txt) · [Sample SQLite database](evidence/sample.db)

The test started with four approved files. Each check ran in a new Python process against the same database. The sample database contains paths from the test machine. Use the [demo](demo.md) to create your own.

## Expected and observed counts

Each cell shows **expected / observed**. Changes accumulate down the table. After testing a rename, the file was moved back and then deleted.

| Step | Unchanged | Modified | Deleted | Added | Unverified |
| --- | --- | --- | --- | --- | --- |
| Restart with no edits | 4 / 4 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Change abc to abd | 3 / 3 | 1 / 1 | 0 / 0 | 0 / 0 | 0 / 0 |
| Add one file | 3 / 3 | 1 / 1 | 0 / 0 | 1 / 1 | 0 / 0 |
| Add two nested files | 3 / 3 | 1 / 1 | 0 / 0 | 3 / 3 | 0 / 0 |
| Edit a second file | 2 / 2 | 2 / 2 | 0 / 0 | 3 / 3 | 0 / 0 |
| Rename old.txt | 1 / 1 | 2 / 2 | 1 / 1 | 4 / 4 | 0 / 0 |
| Delete old.txt | 1 / 1 | 2 / 2 | 1 / 1 | 3 / 3 | 0 / 0 |
| Repeat | 1 / 1 | 2 / 2 | 1 / 1 | 3 / 3 | 0 / 0 |
| Deny reading empty.txt | 0 / 0 | 2 / 2 | 1 / 1 | 3 / 3 | 1 / 1 |

The repeated output matched exactly. The reference database stayed byte-for-byte identical. Duplicate initialization and a missing directory both returned exit code 2 as expected. Loss of read access returned 1 and left the deletion count unchanged.

## Captured output

These screenshots show the Linux run log in a text viewer. The database summary abbreviates hashes for readability.

### Initial scan

![File paths, sizes and SHA-256 hashes](evidence/initial.png)

### Database after reopening

![Four verified rows with timestamps and no foreign key violations](evidence/storage.png)

### Comparison

![Two modified files, both hash pairs, three additions, one deletion and an unchanged file](evidence/comparison.png)

### Permission check

![The unreadable file appears under Unverified](evidence/denied.png)

The earlier SQLite exercise has its own [storage output](evidence/evidence_run.png) and [test capture](evidence/tests.png).
