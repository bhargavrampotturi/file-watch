import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from hashing import sha256
from monitor import demo


class ProjectTests(unittest.TestCase):
    def test_content(self):
        with TemporaryDirectory() as folder:
            a, b = Path(folder)/"a", Path(folder)/"b"
            a.write_bytes(b"abc")
            b.write_bytes(b"abc")
            self.assertEqual(sha256(a), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
            self.assertEqual(sha256(a), sha256(b))
            b.write_bytes(b"abd")
            self.assertNotEqual(sha256(a), sha256(b))

    def test_events(self):
        demo()
