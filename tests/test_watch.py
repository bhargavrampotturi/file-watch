"""Watchdog integration tests. No production folders or privileged access required."""
from contextlib import redirect_stdout
from datetime import datetime, timezone
import io
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from hashing import sha256
from sqlite_fim.__main__ import initialize
from sqlite_fim.fim_db import FIMDatabase
from sqlite_fim.watch import Change, coalesce, process


class LiveTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "files"
        self.folder = self.root / "nested"
        self.folder.mkdir(parents=True)
        self.notes = self.folder / "notes.txt"
        self.notes.write_text("abc")
        self.old = self.root / "old.log"
        self.old.touch()
        self.database = self.base / "ref.db"
        with redirect_stdout(io.StringIO()):
            initialize(self.database, self.root)
        self.store = FIMDatabase(self.database)
        self.addCleanup(self.store.db.close)
        self.approved = self.store.reference(self.root)
        self.before = self.snapshot()

    def snapshot(self):
        return [list(self.store.db.execute(f"SELECT * FROM {table} ORDER BY 1"))
                for table in ("monitored_files", "file_hashes", "baseline_records", "monitor_root")]

    def tearDown(self):
        self.assertEqual(self.snapshot(), self.before)

    def run_change(self, kind, path, previous=None):
        change = Change(datetime.now(timezone.utc), kind, path, previous)
        return process(change, self.root, self.approved, self.store)

    def test_metadata_change_and_return_to_approved_content(self):
        self.notes.touch()
        self.assertEqual(self.run_change("Modified", self.notes)["detail"], "Unchanged")
        self.notes.write_text("abd")
        row = self.run_change("Modified", self.notes)
        self.assertEqual(row["current_sha256"], sha256(self.notes))
        self.assertEqual(row["baseline_sha256"], self.approved[self.notes])
        self.notes.write_text("abc")
        self.assertEqual(self.run_change("Modified", self.notes)["detail"], "Unchanged")
        self.assertEqual([r["event_id"] for r in self.store.events(2)], [2, 3])
        with self.assertRaises(ValueError):
            self.store.events(0)

    def test_invalid_move_rolls_back(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.insert_event(datetime.now(timezone.utc), self.notes,
                                    "Moved", None, "Processed", "missing source")
        self.assertFalse(list(self.store.events()))

    def test_failed_read_never_becomes_deletion(self):
        with patch("sqlite_fim.watch.sha256", side_effect=PermissionError("denied")):
            row = self.run_change("Modified", self.notes)
        self.assertEqual(row["detection_status"], "Failed")
        self.assertIn("denied", row["detail"])
        self.assertEqual(self.run_change("Deleted", self.notes)["detection_status"], "Failed")
        self.notes.unlink()
        self.assertEqual(self.run_change("Deleted", self.notes)["detection_status"], "Processed")

    def test_symlink_parent_and_outside_file(self):
        external = self.folder.rename(self.base / "external")
        self.folder.symlink_to(external, target_is_directory=True)
        for path in (self.notes, external / "notes.txt", self.root / ".." / "ref.db"):
            with patch("sqlite_fim.watch.sha256") as hash_file:
                self.assertEqual(self.run_change("Created", path)["detection_status"], "Failed")
                hash_file.assert_not_called()

    def test_file_changes_during_hashing(self):
        def change(path):
            digest = sha256(path)
            path.write_text("different length")
            return digest
        with patch("sqlite_fim.watch.sha256", side_effect=change):
            self.assertEqual(self.run_change("Modified", self.notes)["detection_status"], "Failed")

    def test_bursts_do_not_merge_different_paths_or_lifetimes(self):
        now = datetime.now(timezone.utc)
        create = Change(now, "Created", self.notes)
        edit = Change(now, "Modified", self.notes)
        delete = Change(now, "Deleted", self.notes)
        other = Change(now, "Modified", self.old)
        move = Change(now, "Moved", self.old, self.notes)
        batch = [create, edit, other, edit, other, delete, create, move, edit]
        self.assertEqual(list(coalesce(batch)), [create, other, delete, create, move, edit])
        self.assertEqual(list(coalesce([edit, edit, edit])), [edit])

    def test_sqlite_error_is_visible(self):
        self.store.db.execute("PRAGMA query_only=ON")
        with self.assertRaisesRegex(RuntimeError, "Could not log"):
            self.run_change("Modified", self.notes)
        self.assertEqual(list(self.store.events()), [])

    def test_migrate_older_database_and_reject_wrong_folder(self):
        self.store.db.execute("DROP TABLE event_log")
        out = self.cli("watch", self.folder, self.database)
        self.assertIn("original baseline root", out.stderr)
        self.assertIsNone(self.store.db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='event_log'").fetchone())
        with FIMDatabase(self.database) as db:
            self.assertEqual(list(db.events()), [])
        self.assertEqual(self.cli("events", self.database).returncode, 0)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "sqlite_fim", *args],
                              text=True, capture_output=True, timeout=8)

    def start(self):
        log = (self.base / "terminal.log").open("w+")
        self.addCleanup(log.close)
        proc = subprocess.Popen([sys.executable, "-m", "sqlite_fim", "watch",
                                 self.root, self.database], stdout=log, stderr=log)
        self.addCleanup(self.cleanup_process, proc)
        self.wait_for(lambda: "Watching " in Path(log.name).read_text(), proc)
        return proc

    @staticmethod
    def cleanup_process(proc):
        if proc.poll() is None:
            proc.kill()
            proc.wait()

    def wait_for(self, condition, proc):
        end = time.monotonic() + 6
        while not condition():
            if proc.poll() is not None or time.monotonic() >= end:
                self.fail((self.base / "terminal.log").read_text())
            time.sleep(0.02)

    def stop(self, proc):
        proc.send_signal(signal.SIGINT)
        self.assertEqual(proc.wait(timeout=6), 0, (self.base / "terminal.log").read_text())

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux inotify demo")
    def test_recursive_watch_restart_history_and_comparison(self):
        proc = self.start()
        new = self.folder / "new.txt"
        new.write_text("hello")
        self.wait_for(lambda: self.store.event(1), proc)
        for i in range(10):
            self.notes.write_text(str(i))
        self.wait_for(lambda: self.store.event(2), proc)
        self.old.unlink()
        self.wait_for(lambda: self.store.event(3), proc)
        dest = new.rename(self.root / "moved.txt")
        self.wait_for(lambda: self.store.event(4), proc)
        self.stop(proc)
        rows = list(self.store.events())
        self.assertEqual([r["event_type"] for r in rows], ["Created", "Modified", "Deleted", "Moved"])
        self.assertEqual(rows[0]["detail"], "Newly added")
        self.assertEqual(rows[1]["current_sha256"], sha256(self.notes))
        self.assertEqual(rows[1]["detail"], "Modified")
        self.assertEqual(rows[3]["previous_path"], str(new))
        self.assertEqual(rows[3]["file_path"], str(dest))
        for row in rows:
            self.assertEqual(row["detection_status"], "Processed")
            self.assertEqual(datetime.fromisoformat(row["timestamp"]).tzinfo, timezone.utc)
        proc = self.start()
        self.assertEqual(rows, list(self.store.events()))
        self.notes.write_text("abc")
        self.wait_for(lambda: self.store.event(5), proc)
        self.stop(proc)
        history = self.cli("events", self.database, "--limit", "2")
        self.assertEqual(history.returncode, 0)
        self.assertIn(str(new), history.stdout)
        self.assertIn("#5 ", history.stdout)
        self.assertNotIn("#3 ", history.stdout)
        result = self.store.compare(self.root)
        self.assertEqual(result["Unchanged"], [self.notes])
        self.assertEqual(result["Deleted"], [self.old])
        self.assertEqual(result["Newly added"], [dest])

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux inotify demo")
    def test_new_subdirectory_and_rapid_rename(self):
        proc = self.start()
        deep = self.folder / "later"
        deep.mkdir()
        path = deep / "one"
        path.write_text("first")
        self.wait_for(lambda: self.store.event(1), proc)
        second = path.rename(deep / "two")
        third = second.rename(deep / "three")
        self.wait_for(lambda: self.store.event(3), proc)
        self.stop(proc)
        rows = list(self.store.events())
        self.assertEqual([(r["event_type"], r["file_path"]) for r in rows],
                         [("Created", str(path)), ("Moved", str(second)), ("Moved", str(third))])
        # The intermediate name vanished before the batch could hash it.
        self.assertEqual(rows[-1]["detection_status"], "Processed")
        self.assertEqual(rows[-1]["previous_path"], str(second))

    @unittest.skipUnless(sys.platform.startswith("linux") and os.geteuid() != 0,
                         "requires non-root Linux")
    def test_live_permission_failure_and_recovery_then_root_loss(self):
        proc = self.start()
        try:
            self.notes.chmod(0)
            self.wait_for(lambda: self.store.event(1), proc)
            self.assertEqual(self.store.event(1)["detection_status"], "Failed")
        finally:
            self.notes.chmod(0o600)
        self.wait_for(lambda: self.store.event(2), proc)
        self.assertEqual(self.store.event(2)["detection_status"], "Processed")
        self.root.rename(self.base / "gone")
        self.assertNotEqual(proc.wait(timeout=6), 0)
        self.assertNotIn("Deleted", [r["event_type"] for r in self.store.events()])
