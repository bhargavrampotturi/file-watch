"""Deletion checks against real approved SQLite rows and temporary files."""
import io
import os
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from baseline import scan_directory
from sqlite_fim.__main__ import initialize, report
from sqlite_fim.fim_db import FIMDatabase


class DeletedFiles(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root = base / "files"
        self.paths = [self.root / name for name in
                      ("docs/notes.txt", "docs/reports/q4.csv", "logs/app.log", "status.txt")]
        for path in self.paths:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"abc")
        self.db = base / "ref.db"
        with redirect_stdout(io.StringIO()):
            initialize(self.db, self.root)
        self.before = self.db.read_bytes()
        self.store = FIMDatabase(self.db, readonly=True)
        self.addCleanup(self.store.db.close)

    def tearDown(self):
        self.assertEqual(self.before, self.db.read_bytes())

    def compare(self):
        return self.store.compare(self.root)

    def test_clean_then_one_then_multiple_and_restore(self):
        self.assertEqual(set(self.store.active_hashes(self.root)), set(self.paths))
        self.assertEqual(self.compare()["Deleted"], [])
        _, csv, log, _ = self.paths
        csv.unlink()
        self.assertEqual(self.compare()["Deleted"], [csv])
        log.unlink()
        result = self.compare()
        self.assertEqual(result["Deleted"], [csv, log])
        self.assertEqual(result, self.compare())
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(report(result, self.root), 0)
        self.assertIn("Deleted (2)\n  'docs/reports/q4.csv'\n  'logs/app.log'\n",
                      output.getvalue())
        csv.write_bytes(b"abc")
        self.assertIn(csv, self.compare()["Unchanged"])
        self.assertEqual(self.compare()["Deleted"], [log])

    def test_removed_directory_and_rename(self):
        notes, csv, log, status = self.paths
        csv.unlink()
        csv.parent.rmdir()
        new = status.rename(self.root / "ready.txt")
        result = self.compare()
        self.assertEqual(result["Deleted"], [csv, status])
        self.assertEqual(result["Newly added"], [new])
        self.assertEqual(result["Unchanged"], [notes, log])
        self.assertFalse(result["Modified"])
        self.assertFalse(result["Unverified"])

    @unittest.skipUnless(os.name == "posix" and os.geteuid() != 0, "requires non-root POSIX")
    def test_real_permission_denial_and_recovery(self):
        notes, csv, log, _ = self.paths
        log.unlink()
        folder = notes.parent
        mode = folder.stat().st_mode
        try:
            folder.chmod(0)
            if os.access(folder, os.R_OK):
                self.skipTest("filesystem bypassed permission restriction")
            result = self.compare()
            self.assertEqual(result["Deleted"], [log])
            self.assertEqual(set(result["Unverified"]), {folder, notes, csv})
            with redirect_stdout(io.StringIO()):
                self.assertEqual(report(result, self.root), 1)
        finally:
            folder.chmod(mode)
        self.assertFalse(self.compare()["Unverified"])

    def test_reappearing_file_is_not_deleted(self):
        def restore(root):
            snapshot = scan_directory(root)
            self.paths[0].touch()
            return snapshot

        self.paths[0].unlink()
        with patch("baseline.scan_directory", restore):
            result = self.compare()
        self.assertFalse(result["Deleted"])
        self.assertIn(self.paths[0], result["Unverified"])

    def test_parent_replaced_with_link(self):
        folder = self.paths[0].parent
        folder.rename(self.root.parent / "saved")
        folder.symlink_to(self.root.parent / "missing", target_is_directory=True)
        result = self.compare()
        self.assertFalse(result["Deleted"])
        self.assertEqual(set(result["Unverified"]), set(self.paths[:2]))

    def test_root_replaced_during_walk_aborts_report(self):
        def replace(root):
            root.rename(root.with_name("saved"))
            root.mkdir()
            return scan_directory(root)

        with patch("baseline.scan_directory", replace):
            with self.assertRaisesRegex(OSError, "root changed"):
                self.compare()
