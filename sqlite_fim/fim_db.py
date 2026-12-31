"""Local FIM storage. Use one FIMDatabase per worker, as a context manager."""
import hashlib
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def utc(value=None):
    value = value if value is not None else datetime.now(timezone.utc)
    if value.utcoffset() is None:
        raise ValueError("Timestamp requires a timezone")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def key(path):
    return os.path.normcase(str(Path(path).expanduser().resolve()))


def signature(s):
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


class FIMDatabase:
    def __init__(self, database, *, readonly=False):
        if readonly:
            uri = Path(database).resolve(strict=True).as_uri() + "?mode=ro"
            self.db = sqlite3.connect(uri, uri=True)
            self.db.row_factory = sqlite3.Row
            return
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf8")
        self.db = sqlite3.connect(database, timeout=5, isolation_level="IMMEDIATE")
        self.db.row_factory = sqlite3.Row
        try:
            self.db.executescript(schema)
        except sqlite3.Error:
            self.db.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    def _transaction(self, nested):
        from contextlib import nullcontext
        if nested and not self.db.in_transaction:
            raise RuntimeError("Expected an open transaction")
        return nullcontext() if nested else self.db

    def record(self, path, size, modified_at, sha256, calculated_at=None, *,
               insert_only=False, in_transaction=False):
        """Atomically store metadata and an observation. Return (file_id, hash_id)."""
        name = key(path)
        p = Path(name)
        if type(size) is not int or size < 0 or size >= 2**63:
            raise ValueError("Invalid byte count")
        if not isinstance(sha256, str) or not sha256.isascii():
            raise ValueError("Expected an ASCII hex string")
        sql = """INSERT INTO monitored_files
                 (file_name,file_path,file_size,extension,modified_at)
                 VALUES (?,?,?,?,?)"""
        if not insert_only:
            sql += """ ON CONFLICT(file_path) DO UPDATE SET
                       file_size=excluded.file_size, modified_at=excluded.modified_at"""
        # Connection context rolls back both statements on any failure.
        with self._transaction(in_transaction):
            self.db.execute(sql, (p.name, name, size, p.suffix, utc(modified_at)))
            fid = self.db.execute("SELECT file_id FROM monitored_files WHERE file_path=?",
                                  (name,)).fetchone()[0]
            cur = self.db.execute("""INSERT INTO file_hashes(file_id,sha256,calculated_at)
                                     VALUES (?,?,?)""", (fid, sha256.lower(), utc(calculated_at)))
            return fid, cur.lastrowid

    def scan(self, path, *, insert_only=False):
        """Stream a regular file and reject visible changes during the read."""
        p = Path(key(path))
        if not p.is_file():
            raise OSError(f"Expected a regular file: {p}")
        digest = hashlib.sha256()
        with p.open("rb") as stream:
            s = os.fstat(stream.fileno())
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
            if signature(s) != signature(os.fstat(stream.fileno())) or signature(s) != signature(p.stat()):
                raise OSError(f"File changed while hashing: {p}")
        return self.record(p, s.st_size, datetime.fromtimestamp(s.st_mtime, timezone.utc),
                           digest.hexdigest(), insert_only=insert_only)

    def approve(self, file_id, hash_id, *, replace=False, in_transaction=False):
        """Approve only the specified latest observation. Replacement is explicit."""
        with self._transaction(in_transaction):
            if not in_transaction:
                self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("""SELECT hash_id,sha256 FROM file_hashes
                WHERE file_id=? ORDER BY hash_id DESC LIMIT 1""", (file_id,)).fetchone()
            if row is None or row["hash_id"] != hash_id:
                raise ValueError("Missing, unrelated or stale observation")
            if replace:
                self.db.execute("""UPDATE baseline_records SET status='retired'
                                   WHERE file_id=? AND status='active'""", (file_id,))
            return self.db.execute("""INSERT INTO baseline_records
                (file_id,hash_id,original_sha256,created_at) VALUES (?,?,?,?)""",
                (file_id, hash_id, row["sha256"], utc())).lastrowid

    def baseline(self, file_id):
        return self.db.execute("""SELECT * FROM baseline_records
            WHERE file_id=? AND status='active'""", (file_id,)).fetchone()

    def get(self, path):
        return self.db.execute("SELECT * FROM integrity_report WHERE file_path=?",
                               (key(path),)).fetchone()

    def files(self):
        return self.db.execute("SELECT * FROM integrity_report ORDER BY file_id").fetchall()

    def history(self, file_id):
        return self.db.execute("SELECT * FROM file_hashes WHERE file_id=? ORDER BY hash_id",
                               (file_id,)).fetchall()

    def active_hashes(self, root):
        """Scope approved paths lexically. Old paths may no longer resolve."""
        rows = self.db.execute("""
            SELECT f.file_path, b.original_sha256
            FROM baseline_records AS b
            JOIN monitored_files AS f ON f.file_id = b.file_id
            WHERE b.status = 'active'
        """)
        return {Path(name): digest for name, digest in rows
                if root in Path(name).parents}

    def insert_event(self, timestamp, path, kind, previous, status, detail,
                     baseline_hash=None, current_hash=None):
        """Commit before displaying the ID. No approvals or observations change."""
        with self.db:
            cursor = self.db.execute("""
                INSERT INTO event_log(timestamp, file_path, event_type, previous_path,
                                      detection_status, detail, baseline_sha256, current_sha256)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (utc(timestamp), str(path), kind, str(previous) if previous else None,
                  status, detail, baseline_hash, current_hash))
            return cursor.lastrowid

    def event(self, event_id):
        return self.db.execute("SELECT * FROM event_log WHERE event_id=?", (event_id,)).fetchone()

    def events(self, limit=50):
        """Stream the most recent N records in insertion order."""
        if limit is None:
            return self.db.execute("SELECT * FROM event_log ORDER BY event_id")
        if limit < 1:
            raise ValueError("Limit must be positive")
        return self.db.execute("""
            SELECT * FROM (SELECT * FROM event_log ORDER BY event_id DESC LIMIT ?)
            ORDER BY event_id
        """, (limit,))

    def reference(self, root):
        """Validate the monitored root for either live or full comparisons."""
        bound = self.db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='monitor_root'"
        ).fetchone()
        if bound and [r[0] for r in self.db.execute("SELECT path FROM monitor_root")] != [str(root)]:
            raise ValueError("Directory differs from the original baseline root")
        baseline = self.active_hashes(root)
        if not bound and not baseline:
            raise ValueError("No active baseline found for this directory")
        return baseline

    def compare(self, directory):
        """Read a fresh snapshot without recording or approving observations."""
        from baseline import scan_directory

        root = Path(directory).expanduser().resolve(strict=True)
        baseline = self.reference(root)
        root_before = root.lstat()
        snapshot = scan_directory(root)
        current = {Path(p): h for p, h in snapshot["files"].items()}
        errors = {Path(p): msg for p, msg in snapshot["errors"].items()}
        result = {"Unchanged": [], "Modified": {}, "Deleted": [],
                  "Newly added": [],
                  "Unverified": errors}

        for path in sorted(current):
            category = classify(baseline.get(path), current[path])
            if category == "Modified":
                result[category][path] = (baseline[path], current[path])
            else:
                result[category].append(path)

        # Only baseline-only paths need a second filesystem check.
        candidates = baseline.keys() - current.keys()
        result["Deleted"] = confirmed_deletions(root, candidates, errors)
        # A different directory at the same name invalidates the whole report.
        if not os.path.samestat(root_before, root.lstat()):
            raise OSError(f"Monitoring root changed during comparison: {root}")
        return result


def classify(approved, current):
    """Use the same path and digest rules in compare and watch."""
    if approved is None:
        return "Newly added"
    return "Unchanged" if approved == current else "Modified"


def confirmed_deletions(root, candidates, errors):
    """Return confirmed missing paths and add uncertain paths to the error map."""
    deleted = []
    for path in sorted(candidates):
        if path in errors:
            continue
        if any(parent in errors for parent in path.parents):
            errors[path] = "Parent directory could not be scanned"
            continue
        reason = check_missing(root, path)
        if reason is None:
            deleted.append(path)
        else:
            errors[path] = reason
    return deleted


def check_missing(root, path):
    """Confirm absence without following a replacement directory symlink."""
    import stat

    node = root
    try:
        for part in path.relative_to(root).parts:
            node = node / part
            if not stat.S_ISDIR(node.lstat().st_mode):
                return f"Skipped or changed entry: {node}"
        return "Path is now a directory"
    except FileNotFoundError as exc:
        # A disappeared monitoring root invalidates the scan.
        if not root.is_dir():
            raise OSError(f"Monitoring root unavailable: {root}") from exc
        return None
    except OSError as exc:
        return str(exc)
