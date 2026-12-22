import argparse
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from hashing import sha256


class Handler(FileSystemEventHandler):
    def __init__(self):
        self.seen = {kind: Event() for kind in ("created", "modified", "deleted")}

    def record(self, event):
        if not event.is_directory:
            print(event.event_type.upper(), event.src_path, flush=True)
            self.seen[event.event_type].set()

    on_created = record
    on_modified = record
    on_deleted = record

    def expect(self, kind):
        if not self.seen[kind].wait(5):
            raise TimeoutError(f"No {kind} event within five seconds")


@contextmanager
def watch(folder):
    observer = Observer()
    handler = Handler()
    observer.schedule(handler, str(folder), recursive=True)
    observer.start()
    try:
        yield handler
    finally:
        observer.stop()
        observer.join()


def demo():
    with TemporaryDirectory() as folder, watch(folder) as handler:
        path = Path(folder) / "sample.txt"
        path.touch()
        handler.expect("created")
        before = sha256(path)
        print("Empty file", before)
        handler.seen["modified"].clear()
        path.write_bytes(b"abc")
        handler.expect("modified")
        after = sha256(path)
        print("After writing abc", after)
        if before == after:
            raise RuntimeError("Expected distinct hashes")
        path.unlink()
        handler.expect("deleted")
        print("PASS • distinct hashes and all three file events")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo", action="store_true")
    mode.add_argument("--watch", type=Path)
    args = parser.parse_args()
    if args.demo:
        demo()
    elif args.watch.is_dir():
        with watch(args.watch):
            print("Watching", args.watch, "until Ctrl+C", flush=True)
            try:
                Event().wait()
            except KeyboardInterrupt:
                pass
    else:
        parser.error("Choose an existing directory")
