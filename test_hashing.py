"""Run with python -m unittest -v from this directory."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import mock_open, patch

from hashing import CHUNK_SIZE, HashingError, sha256


class FileHashTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sample.txt"
        self.path.write_bytes(b"abc")

    def test_text_and_repeat_scan(self):
        expected = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        self.assertEqual(sha256(self.path), expected)
        self.assertEqual(sha256(str(self.path)), expected)

    def test_one_bit_edit(self):
        before = sha256(self.path)
        self.path.write_bytes(b"abb")
        self.assertNotEqual(sha256(self.path), before)

    def test_empty(self):
        self.path.write_bytes(b"")
        self.assertEqual(
            sha256(self.path),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        )

    def test_large_binary_with_partial_last_chunk(self):
        expected = hashlib.sha256()
        block = bytes(range(256)) * 256
        with self.path.open("wb") as output:
            for _ in range(512):  # 32 MiB generated in 64 KiB blocks
                output.write(block)
                expected.update(block)
            output.write(b"end")
            expected.update(b"end")
        self.assertEqual(sha256(self.path), expected.hexdigest())

    def test_missing(self):
        self.path.unlink()
        with self.assertRaises(FileNotFoundError):
            sha256(self.path)

    def test_invalid_paths(self):
        for path, error in [("", ValueError), ("a\0b", ValueError),
                            (None, TypeError), (3, TypeError), (b"abc", TypeError),
                            (self.path.parent, IsADirectoryError)]:
            with self.subTest(path=path), self.assertRaises(error):
                sha256(path)

    def test_permission_denied(self):
        # Mocking makes this deterministic even with elevated privileges.
        with patch("pathlib.Path.open", side_effect=PermissionError("denied")):
            with self.assertRaises(PermissionError):
                sha256(self.path)

    def test_failed_read_after_partial_data(self):
        opener = mock_open()
        stream = opener.return_value
        stream.read.side_effect = [b"partial", OSError("read failed")]
        with patch("pathlib.Path.open", opener), self.assertRaises(OSError):
            sha256(self.path)
        stream.read.assert_called_with(CHUNK_SIZE)
        stream.__exit__.assert_called_once()

    def test_unexpected_failure_preserves_cause(self):
        with patch("hashing.hashlib.sha256", side_effect=RuntimeError("backend")):
            with self.assertRaises(HashingError) as caught:
                sha256(self.path)
        self.assertIsInstance(caught.exception.__cause__, RuntimeError)


if __name__ == "__main__":
    unittest.main()
