"""Run with python -m unittest -v."""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from baseline import create_baseline, scan_directory
from hashing import HashingError, sha256


class BaselineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "input"
        self.root.mkdir()
        self.output = self.root.parent / "reference.json"
        self.good = self.root / "z.txt"
        self.good.write_bytes(b"keep")

    def test_exact_json_mapping(self):
        nested = self.root / "one" / "two"
        nested.mkdir(parents=True)
        (nested / "z.txt").write_bytes(b"different")
        (nested / "empty.log").touch()
        (self.root / "large file.bin").write_bytes(bytes(range(256)) * 5000)
        (self.root / ".hidden").write_text("hidden")
        record = create_baseline(self.root, self.output)
        saved = json.loads(self.output.read_text())
        expected = {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(saved, record)
        self.assertEqual(saved["files"], expected)
        self.assertTrue(saved["complete"])
        self.assertIsNotNone(datetime.fromisoformat(saved["created_at"]).tzinfo)

    @unittest.skipUnless(os.name == "posix" and os.geteuid() != 0, "needs POSIX permissions")
    def test_permission_denied(self):
        blocked = self.root / "a.csv"
        blocked.touch(mode=0)
        record = create_baseline(self.root, self.output)
        self.assertFalse(record["complete"])
        self.assertIn(str(blocked), record["errors"])
        self.assertEqual(record["files"], {str(self.good): sha256(self.good)})

    def test_hash_failure(self):
        def failing(path):
            raise HashingError("Hash failed")
        self.assertEqual(scan_directory(self.root, failing)["errors"],
                         {str(self.good): "Hash failed"})

    def test_changed_during_read(self):
        def unstable(path):
            digest = sha256(path)
            path.write_bytes(b"replacement")
            return digest
        self.assertIn(str(self.good), scan_directory(self.root, unstable)["errors"])

    def test_output_protection(self):
        with self.assertRaises(ValueError):
            create_baseline(self.root, self.root / "inside.json")
        self.output.write_bytes(b"original")
        with self.assertRaises(FileExistsError):
            create_baseline(self.root, self.output)
        self.assertEqual(self.output.read_bytes(), b"original")

    def test_missing_directory(self):
        with self.assertRaises(FileNotFoundError):
            create_baseline(self.root / "missing", self.output)
        self.assertFalse(self.output.exists())

    def test_empty_directory(self):
        self.good.unlink()
        self.assertEqual(scan_directory(self.root)["files"], {})

    def test_saved_reference_for_later_comparison(self):
        removed = self.root / "removed.csv"
        removed.touch()
        create_baseline(self.root, self.output)
        self.good.write_bytes(b"updated")
        removed.unlink()
        added = self.root / "added.txt"
        added.touch()

        old = json.loads(self.output.read_text())["files"]
        current = scan_directory(self.root)
        self.assertTrue(current["complete"])
        new = current["files"]
        self.assertEqual(new.keys() - old.keys(), {str(added)})
        self.assertEqual(old.keys() - new.keys(), {str(removed)})
        changed = {p for p in old.keys() & new.keys() if old[p] != new[p]}
        self.assertEqual(changed, {str(self.good)})
