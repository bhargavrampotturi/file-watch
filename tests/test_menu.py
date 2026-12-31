"""Exercise the same entry point as an operator, on disposable files."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from main import run
from sqlite_fim.application import create_reference, prepare
from sqlite_fim.fim_db import FIMDatabase


class MenuTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "files"
        self.root.mkdir()
        self.db = self.base / "reference.db"

    def menu(self, *choices, isolated=False):
        command = [sys.executable]
        if isolated:
            command.append("-S")
        command += [str(Path(__file__).resolve().parents[1] / "main.py"),
                    "--db", str(self.db)]
        return subprocess.run(command, input="\n".join(map(str, choices)) + "\n",
                              capture_output=True, text=True, check=True, timeout=10).stdout

    def test_reopen_empty_reference_and_refuse_replacement(self):
        self.assertIn("Approved 0", self.menu(2, self.root, 3, 7))
        (self.root / "new").touch()
        output = self.menu(3, 5, 6, 7)
        for message in ("already exists", "Newly added (1)", "No events recorded"):
            self.assertIn(message, output)

    def test_bad_input_recovers(self):
        output = self.menu("x", 2, "", 2, self.root / "absent", 2, self.base,
                           4, 2, self.root, 3, 7)
        for message in ("Choose a number", "Enter a directory", "absent",
                        "outside", "Select a directory", "Approved 0"):
            self.assertIn(message, output)

    def test_dependency_missing(self):
        output = self.menu(2, self.root, 3, 4, 5, 7, isolated=True)
        self.assertIn("pip install", output)
        self.assertIn("Unchanged (0)", output)

    def test_database_failure(self):
        self.db.mkdir()
        self.assertIn("Error:", self.menu(1, 7))

    def test_observer_failure(self):
        output = StringIO()
        with patch("builtins.input", side_effect=["2", str(self.root), "3", "4", "6", "7"]), \
                patch("sqlite_fim.watch.Observer.start", side_effect=OSError("watch failed")), \
                redirect_stdout(output):
            run(self.db)
        self.assertIn("watch failed", output.getvalue())
        self.assertIn("No events recorded", output.getvalue())

    def test_partial_approval_rolled_back(self):
        prepare(self.db)
        for name in ("a", "b"):
            (self.root / name).touch()
        with FIMDatabase(self.db) as store, redirect_stdout(StringIO()):
            with patch.object(store, "approve", side_effect=[1, PermissionError("denied")]):
                with self.assertRaisesRegex(OSError, "Incomplete baseline"):
                    create_reference(store, self.root)
            self.assertEqual(store.db.execute("SELECT count(*) FROM monitored_files").fetchone()[0], 0)
            self.assertEqual(create_reference(store, self.root), 2)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux inotify")
    def test_termination_reopen_and_resume(self):
        import signal
        import time

        note = self.root / "notes"
        note.write_text("original")
        self.menu(2, self.root, 3, 7)
        log = self.base / "session.log"

        def wait_for(token, process):
            end = time.monotonic() + 6
            while token not in log.read_text():
                if time.monotonic() >= end or process.poll() is not None:
                    self.fail(log.read_text())
                time.sleep(0.02)

        for index in (1, 2):
            with log.open("w") as output, subprocess.Popen(
                [sys.executable, "main.py", "--db", self.db], stdin=subprocess.PIPE,
                stdout=output, stderr=output, text=True
            ) as proc:
                try:
                    proc.stdin.write("4\n")
                    proc.stdin.flush()
                    wait_for("Watching ", proc)
                    note.write_text(str(index))
                    wait_for(f"#{index} ", proc)
                    proc.send_signal(signal.SIGTERM)
                    self.assertEqual(proc.wait(timeout=5), 0)
                finally:
                    if proc.poll() is None:
                        proc.kill()
        output = self.menu(6, 5, 7)
        for text in ("#1 ", "#2 ", "Modified (1)"):
            self.assertIn(text, output)

    def test_relocated_database_cannot_monitor_itself(self):
        self.menu(2, self.root, 3, 7)
        self.db = self.db.rename(self.root / "moved.db")
        output = self.menu(4, 5, 6, 7)
        self.assertIn("Keep the database outside", output)
        self.assertNotIn("Watching ", output)
        self.assertIn("No events recorded", output)

    def test_wrong_selection_keeps_approved_directory(self):
        self.menu(2, self.root, 3, 7)
        other = self.base / "other"
        other.mkdir()
        output = self.menu(2, other, 5, 7)
        self.assertIn("Baseline belongs to", output)
        self.assertNotIn("Scanned ", output)
        self.assertIn("Unchanged (0)", output)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux symlinks")
    def test_replaced_directory_cannot_redirect_monitor(self):
        self.menu(2, self.root, 3, 7)
        original = self.root.rename(self.base / "previous")
        self.root.symlink_to(original, target_is_directory=True)
        output = self.menu(4, 7)
        self.assertIn("different location", output)
        self.assertNotIn("Watching ", output)
