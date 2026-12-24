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
    def __init__(self, database):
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

    def record(self, path, size, modified_at, sha256, calculated_at=None, *,
               insert_only=False):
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
        with self.db:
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

    def approve(self, file_id, hash_id, *, replace=False):
        """Approve only the specified latest observation. Replacement is explicit."""
        with self.db:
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
