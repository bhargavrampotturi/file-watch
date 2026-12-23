import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scanner import scan


class ScannerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.errors = []

    def collect(self):
        return list(scan(self.root, lambda p, e: self.errors.append((p, e))))

    def test_nested_metadata(self):
        path = self.root / "a/b/c/file.txt"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"abc")
        os.utime(path, (1704067200, 1704067200))
        (self.root / "README").touch()
        first, last = self.collect()
        self.assertEqual(first.extension, "")
        self.assertEqual((last.path, last.name, last.extension, last.file_type,
                          last.size_bytes, last.modified_utc),
                         (str(path), "file.txt", ".txt", "text/plain", 3,
                          "2024-01-01T00:00:00Z"))
        self.assertFalse(self.errors)

    def test_empty_directory(self):
        self.assertEqual(self.collect(), [])
        self.assertFalse(self.errors)

    def test_invalid_roots(self):
        path = self.root / "missing"
        with self.assertRaises(FileNotFoundError):
            list(scan(path, self.fail))
        path.touch()
        with self.assertRaises(NotADirectoryError):
            list(scan(path, self.fail))

    def test_file_permission_error(self):
        for name in ("a", "b"):
            (self.root / name).touch()
        original = Path.lstat

        def lookup(path):
            if path.name == "a":
                raise PermissionError("denied")
            return original(path)

        with patch.object(Path, "lstat", lookup):
            self.assertEqual([x.name for x in self.collect()], ["b"])
        self.assertIsInstance(self.errors[0][1], PermissionError)

    @unittest.skipUnless(os.name == "posix", "Requires POSIX permissions")
    def test_locked_directory(self):
        locked = self.root / "a"
        locked.mkdir()
        self.addCleanup(locked.chmod, 0o700)
        locked.chmod(0)
        if os.access(locked, os.R_OK):
            self.skipTest("Account bypasses permission restrictions")
        (self.root / "b").mkdir()
        (self.root / "b/ok").touch()
        self.assertEqual([x.name for x in self.collect()], ["ok"])
        self.assertIsInstance(self.errors[0][1], PermissionError)

    @unittest.skipUnless(os.name == "posix", "POSIX link fixture")
    def test_links_and_fifo(self):
        (self.root / "loop").symlink_to(self.root)
        (self.root / "real").touch()
        (self.root / "alias").symlink_to(self.root / "real")
        os.mkfifo(self.root / "pipe")
        self.assertEqual([x.name for x in self.collect()], ["real"])
