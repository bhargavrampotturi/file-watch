"""Recursive Watchdog input for the SQLite FIM application."""
from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
from queue import Empty, Queue
import signal
import sqlite3
import stat
import sys
from threading import Event
from time import monotonic

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from baseline import fingerprint
from hashing import HashingError, sha256
from .fim_db import check_missing, classify

WINDOW = 0.12  # seconds from the first callback, even under continuous writes


@dataclass(frozen=True)
class Change:
    timestamp: datetime
    kind: str
    path: Path
    previous: Path | None = None


class Handler(FileSystemEventHandler):
    """Never hash files or use the SQLite connection on the dispatcher thread."""

    def __init__(self, inbox):
        self.inbox = inbox

    def on_any_event(self, event):
        # Watchdog 7 separates permission changes from content writes.
        kind = "modified" if event.event_type == "attrib" else event.event_type
        if event.is_directory:
            if kind in ("created", "modified"):
                directory = Path(os.fsdecode(event.src_path))
                if directory.is_dir() and not os.access(directory, os.R_OK | os.X_OK):
                    print(f"Warning: inaccessible folder {directory!r}. Restore access, "
                          "restart watch and run compare.", file=sys.stderr, flush=True)
            return
        if kind not in ("created", "modified", "deleted", "moved"):
            return
        path = Path(os.fsdecode(event.src_path))
        previous = None
        if kind == "moved":
            previous, path = path, Path(os.fsdecode(event.dest_path))
        self.inbox.put(Change(datetime.now(timezone.utc), kind.title(), path, previous))

    def on_events_lost(self, event):
        print("Watchdog lost events. Run compare to reconcile the folder.",
              file=sys.stderr, flush=True)


def coalesce(batch):
    """Fold initial writes into creation and repeated writes into one check.

    A move or deletion separates distinct path lifetimes, even in the same batch.
    """
    pending = set()
    for change in batch:
        if change.kind == "Modified" and change.path in pending:
            continue
        if change.previous:
            pending.discard(change.previous)
        if change.kind == "Deleted":
            pending.discard(change.path)
        else:
            pending.add(change.path)
        yield change


def stable_hash(root, path):
    """Refuse symlink components, special files and visible mid-read changes."""
    node = root
    for part in path.relative_to(root).parts[:-1]:
        node = node / part
        if not stat.S_ISDIR(node.lstat().st_mode):
            raise OSError(f"Unsafe parent: {node}")
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise OSError("Skipped symlink or non-regular file")
    digest = sha256(path)
    if fingerprint(before) != fingerprint(path.lstat()):
        raise OSError("Changed during hashing. Run compare.")
    return digest


def process(change, root, approved, store):
    """Verify a single notification and return only a committed record."""
    path, previous = change.path, change.previous
    original = approved.get(path)
    current = None
    status = "Processed"
    try:
        for item in (path, previous):
            if item is not None and (root not in item.parents or ".." in item.parts):
                raise ValueError("Path outside monitored directory")
        if change.kind == "Deleted":
            reason = check_missing(root, path)
            if reason:
                raise OSError(reason)
            detail = "Approved path missing" if original else "Unapproved path missing"
        else:
            current = stable_hash(root, path)
            detail = classify(original, current)
            if previous:
                reason = check_missing(root, previous)
                if reason:
                    raise OSError(f"Could not confirm old path missing: {reason}")
                source = "approved" if previous in approved else "unapproved"
                detail = f"Moved from {source} path. Destination: {detail}"
    except (OSError, ValueError, HashingError) as exc:
        status, detail = "Failed", f"Unverified: {exc}"
    try:
        event_id = store.insert_event(change.timestamp, path, change.kind, previous,
                                      status, detail, original, current)
    except sqlite3.Error as exc:
        raise RuntimeError(f"Could not log {change.kind} {path!r}: {exc}. "
                           "Restore database access and run compare.") from exc
    return store.event(event_id)


def read_batch(inbox, *, draining=False):
    """Bound latency and memory for each group of callbacks."""
    try:
        first = inbox.get(timeout=0 if draining else WINDOW)
    except Empty:
        return []
    batch = [first]
    deadline = monotonic() + WINDOW
    while len(batch) < 1024:
        remaining = deadline - monotonic()
        if remaining <= 0:
            break
        try:
            batch.append(inbox.get(timeout=0 if draining else remaining))
        except Empty:
            break
    return batch


def monitor(root, store, approved, display, *, exit_requested=None):
    """Run from the main thread. Stop dispatch before draining accepted events."""
    initial = root.lstat()
    inbox = Queue()
    stop = Event()
    observer = Observer()
    observer.schedule(Handler(inbox), str(root), recursive=True)

    def check_root():
        if not os.path.samestat(initial, root.lstat()) or not os.access(root, os.R_OK | os.X_OK):
            raise OSError(f"Monitoring root changed or inaccessible: {root}")

    def warn(exc):
        print(f"Warning: {exc}. Restore access, restart watch and run compare.",
              file=sys.stderr, flush=True)

    check_root()
    for _ in os.walk(root, onerror=warn):
        pass
    try:
        observer.start()
    except Exception:
        observer.stop()
        raise
    previous = signal.signal(signal.SIGINT, lambda *_: stop.set())
    try:
        print(f"Watching {root} recursively | {len(approved)} approved files | UTC | Ctrl+C to stop",
              flush=True)
        while not stop.is_set():
            if exit_requested and exit_requested():
                stop.set()
                break
            batch = read_batch(inbox)
            check_root()
            if not observer.is_alive() or not all(e.is_alive() for e in observer.emitters):
                raise RuntimeError("Watchdog stopped. Check access and run compare.")
            for change in coalesce(batch):
                display(process(change, root, approved, store))
    finally:
        observer.stop()
        observer.join()
        signal.signal(signal.SIGINT, previous)
    print(flush=True)  # Keep the next line separate from the terminal's Ctrl+C echo.
    while batch := read_batch(inbox, draining=True):
        check_root()
        for change in coalesce(batch):
            display(process(change, root, approved, store))
