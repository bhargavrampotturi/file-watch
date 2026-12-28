import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from sqlite_fim.__main__ import initialize
from sqlite_fim.fim_db import FIMDatabase


class Comparison(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root = base / "files"
        self.folder = self.root / "nested"
        self.folder.mkdir(parents=True)
        self.a = self.folder / "a"
        self.b = self.root / "b"
        self.c = self.root / "c"
        for path in (self.a, self.b, self.c):
            path.write_bytes(b"abc")
        self.database = base / "reference.db"
        with patch("builtins.print"):
            initialize(self.database, self.root)
        self.store = FIMDatabase(self.database, readonly=True)
        self.addCleanup(self.store.db.close)

    def compare(self):
        return self.store.compare(self.root)

    def test_sequence(self):
        prior = self.database.read_bytes()
        self.assertEqual(self.compare()["Unchanged"], sorted([self.a, self.b, self.c]))
        self.b.write_bytes(b"ABC")
        expected = tuple(hashlib.sha256(x).hexdigest() for x in (b"abc", b"ABC"))
        self.assertEqual(self.compare()["Modified"], {self.b: expected})
        new = self.folder / "new"
        new.touch()
        self.assertEqual(self.compare()["Newly added"], [new])
        self.c.unlink()
        result = self.compare()
        self.assertEqual(result, {"Unchanged": [self.a], "Modified": {self.b: expected},
                                  "Deleted": [self.c], "Newly added": [new], "Unverified": {}})
        self.assertEqual(result, self.compare())
        self.assertEqual(prior, self.database.read_bytes())

    def test_inaccessible_file(self):
        with patch("scanner.describe", side_effect=PermissionError("denied")):
            result = self.compare()
        self.assertIn(self.a, result["Unverified"])
        self.assertEqual(result["Deleted"], [])

    def test_unreadable_subtree_and_genuine_deletion(self):
        import os
        original = os.scandir

        def restricted(path):
            if Path(path) == self.folder:
                raise PermissionError(13, "denied", str(path))
            return original(path)

        self.c.unlink()
        with patch("os.scandir", restricted):
            result = self.compare()
        self.assertIn(self.a, result["Unverified"])
        self.assertEqual(result["Deleted"], [self.c])

    def test_link_replacement(self):
        self.a.unlink()
        self.a.symlink_to(self.b)
        result = self.compare()
        self.assertEqual(result["Deleted"], [])
        self.assertIn(self.a, result["Unverified"])

    def test_scope_and_approval(self):
        with FIMDatabase(self.database) as writer:
            other = self.root.with_name("files-other")
            other.mkdir()
            path = other / "external"
            path.touch()
            writer.approve(*writer.scan(path))
            self.a.write_bytes(b"changed")
            ids = writer.scan(self.a)
            self.assertIn(self.a, self.compare()["Modified"])
            writer.approve(*ids, replace=True)
        path.unlink()
        self.assertIn(self.a, self.compare()["Unchanged"])
        self.assertEqual(self.compare()["Deleted"], [])

    def test_refuse_overwrite(self):
        with self.assertRaises(FileExistsError):
            initialize(self.database, self.root)

    def test_invalid_root(self):
        with self.assertRaises(FileNotFoundError):
            self.store.compare(self.root / "absent")

    def test_nested_additions_and_multiple_edits(self):
        original = self.database.read_bytes()
        self.assertEqual(self.compare()["Newly added"], [])
        first = self.folder / "one"
        first.touch()
        self.assertEqual(self.compare()["Newly added"], [first])
        second = self.root / "other" / "deep" / "two"
        second.parent.mkdir(parents=True)
        second.write_bytes(b"abc")
        self.a.write_bytes(b"abd")
        self.b.write_bytes(b"")
        result = self.compare()
        self.assertEqual(result["Newly added"], sorted([first, second]))
        self.assertEqual(set(result["Modified"]), {self.a, self.b})
        self.assertEqual(result, self.compare())
        self.assertEqual(original, self.database.read_bytes())

    def test_rename(self):
        target = self.a.rename(self.folder / "renamed")
        result = self.compare()
        self.assertEqual(result["Deleted"], [self.a])
        self.assertEqual(result["Newly added"], [target])
        self.assertFalse(result["Modified"])

    def test_wrong_existing_root(self):
        with self.assertRaises(ValueError):
            self.store.compare(self.folder)

    def test_failed_init_leaves_no_reference(self):
        target = self.database.with_name("failed.db")
        with patch("scanner.describe", side_effect=PermissionError("denied")):
            with self.assertRaises(OSError):
                initialize(target, self.root)
        self.assertFalse(target.exists())
