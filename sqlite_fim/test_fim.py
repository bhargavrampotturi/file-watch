import hashlib
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
if __package__:
    from .fim_db import FIMDatabase
else:
    from fim_db import FIMDatabase


class Storage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.path = root / "Bhargav's file.txt"
        self.path.write_bytes(b"abc")
        self.database = root / "test.db"
        self.store = FIMDatabase(self.database)
        self.addCleanup(self.store.db.close)
        self.f, self.h = self.store.scan(self.path)
        self.now = datetime.now(timezone.utc)
        self.digest = hashlib.sha256(b"abc").hexdigest()

    def test_reopen_and_retrieve_multiple_files(self):
        other = self.path.with_name("empty")
        other.touch()
        self.store.scan(other)
        self.store.approve(self.f, self.h)
        with FIMDatabase(self.database) as reopened:
            self.assertEqual(len(reopened.files()), 2)
            self.assertEqual(reopened.get(other)["sha256"], hashlib.sha256(b"").hexdigest())
            self.assertEqual(reopened.get(self.path)["result"], "MATCH")
            self.assertEqual(reopened.baseline(self.f)["original_sha256"], self.digest)
            self.assertIsNone(reopened.get(self.path.with_suffix(".missing")))

    def test_precomputed_hash_and_no_baseline(self):
        fid, _ = self.store.record(self.path, 3, self.now, self.digest.upper(), self.now)
        self.assertEqual(fid, self.f)
        self.assertEqual(self.store.get(self.path)["result"], "UNBASELINED")
        self.assertEqual(self.store.history(fid)[1]["sha256"], self.digest)

    def test_changed_content_and_explicit_reapproval(self):
        self.store.approve(self.f, self.h)
        self.path.write_bytes(b"changed")
        ids = self.store.scan(self.path)
        row = self.store.get(self.path)
        self.assertEqual((row["file_size"], row["result"], row["original_sha256"]),
                         (7, "CHANGED", self.digest))
        self.store.approve(*ids, replace=True)
        self.assertEqual(self.store.get(self.path)["result"], "MATCH")
        self.assertEqual(self.store.db.execute(
            "SELECT status FROM baseline_records WHERE hash_id=?", (self.h,)).fetchone()[0], "retired")

    def test_duplicate_path(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.scan(self.path, insert_only=True)
        self.assertEqual(len(self.store.history(self.f)), 1)

    def test_duplicate_active_baseline(self):
        self.store.approve(self.f, self.h)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.approve(self.f, self.h)

    def test_invalid_digest_rolls_back_update(self):
        for value in ["a"*63, "z"*64, "a"*64+"\0"]:
            with self.assertRaises(sqlite3.IntegrityError):
                self.store.record(self.path, 99, self.now, value)
        self.assertEqual(self.store.get(self.path)["file_size"], 3)
        self.assertEqual(len(self.store.history(self.f)), 1)

    def test_invalid_size_and_timestamp(self):
        for size, moment in [(-1, self.now), (3, datetime(2026, 1, 1))]:
            with self.assertRaises(ValueError):
                self.store.record(self.path, size, moment, self.digest)

    def test_orphan_hash_and_mismatched_baseline(self):
        with self.assertRaises(sqlite3.IntegrityError), self.store.db:
            self.store.db.execute("INSERT INTO file_hashes VALUES(NULL,999,?,?)",
                                  (self.digest, self.now.isoformat()))
        with self.assertRaises(sqlite3.IntegrityError), self.store.db:
            self.store.db.execute("INSERT INTO baseline_records VALUES(NULL,?,?,?,?,'active')",
                                  (self.f, self.h, "0"*64, self.now.isoformat()))

    def test_stale_approval_and_baseline_edit(self):
        self.store.approve(self.f, self.h)
        self.store.scan(self.path)
        with self.assertRaises(ValueError):
            self.store.approve(self.f, self.h, replace=True)
        with self.assertRaises(sqlite3.IntegrityError), self.store.db:
            self.store.db.execute("UPDATE baseline_records SET created_at='2000-01-01'")
        self.assertEqual(self.store.baseline(self.f)["hash_id"], self.h)

    def test_missing_file(self):
        self.path.unlink()
        with self.assertRaises(OSError):
            self.store.scan(self.path)
        self.assertEqual(len(self.store.history(self.f)), 1)
