"""Exercise the repository's scanner, hashing and JSON baseline APIs."""
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from baseline import scan_directory
    from scanner import scan
    from .fim_db import FIMDatabase


@unittest.skipUnless(__package__, "Run from the repository root for integration")
class FileWatchIntegration(unittest.TestCase):
    def test_scanner_digest_and_sqlite_comparison(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "input"
            root.mkdir()
            path = root / "example.txt"
            path.write_bytes(b"first")
            reference = scan_directory(root)
            self.assertTrue(reference["complete"], reference["errors"])
            item, = scan(root, lambda path, exc: self.fail(str(exc)))
            modified = datetime.fromisoformat(item.modified_utc.replace("Z", "+00:00"))
            digest = reference["files"][item.path]
            with FIMDatabase(root.parent / "monitor.db") as db:
                ids = db.record(item.path, item.size_bytes, modified, digest)
                db.approve(*ids)
                self.assertEqual(db.get(path)["result"], "MATCH")
                path.write_bytes(b"second")
                db.scan(path)
                self.assertEqual(db.get(path)["result"], "CHANGED")
                self.assertEqual(db.baseline(ids[0])["original_sha256"], digest)
