"""Interactive File Watch entry point."""
import argparse
from pathlib import Path
import signal
import select
import sys
import sqlite3

from sqlite_fim.application import (create_reference, history, prepare,
                                    select_directory, validate_location)
from sqlite_fim.display import print_event, report
from sqlite_fim.fim_db import FIMDatabase

MENU = """
FILE WATCH   |   File integrity monitoring
1  Initialise database
2  Select directory
3  Create baseline
4  Start live monitoring (Ctrl+C returns to menu)
5  Compare with baseline
6  View historical events
7  Stop monitoring and exit"""
ERRORS = (OSError, ValueError, RuntimeError, sqlite3.Error, OverflowError)


def watch_menu(root, store):
    from sqlite_fim.watch import monitor
    approved = store.reference(root)
    exiting = False

    def check_input():
        nonlocal exiting
        if select.select([sys.stdin], [], [], 0)[0]:
            line = sys.stdin.readline()
            exiting = not line or line.strip() == "7"
        return exiting

    interactive = sys.stdin.isatty() and sys.platform.startswith("linux")
    if interactive:
        print("Enter 7 to exit or press Ctrl+C to return to the menu.")
    monitor(root, store, approved, print_event,
            exit_requested=check_input if interactive else None)
    return exiting


def run(database):
    root = None
    choice = "1"
    while True:
        try:
            if choice == "1":
                database = database.expanduser().resolve()
                root = prepare(database) or root
                print(f"Database ready: {database}")
            elif choice == "2":
                root = select_directory(input("Directory: "), database)
            elif choice == "6":
                with FIMDatabase(database, readonly=True) as store:
                    history(store, print_event)
            elif choice in ("3", "4", "5"):
                if root is None:
                    raise ValueError("Select a directory with option 2 first.")
                validate_location(root, database)
                if not root.is_dir():
                    raise OSError(f"Directory unavailable: {root}")
                if choice == "3":
                    with FIMDatabase(database) as store:
                        count = create_reference(store, root)
                    print(f"Approved {count} files under {root}")
                elif choice == "4":
                    with FIMDatabase(database) as store:
                        if watch_menu(root, store):
                            return
                else:
                    with FIMDatabase(database, readonly=True) as store:
                        report(store.compare(root), root)
            elif choice == "7":
                return
            else:
                print("Choose a number from 1 to 7.")
        except ImportError as exc:
            print(f"{exc}. Run python -m pip install -r requirements.txt")
        except ERRORS as exc:
            print(f"Error: {exc}")
        print(MENU)
        print(f"Directory: {root or '(choose option 2)'}")
        choice = input("Choice: ").strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("run/fim.db"))
    args = parser.parse_args()

    def terminate(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, terminate)
    try:
        run(args.db)
    except (EOFError, KeyboardInterrupt):
        print()
    finally:
        print("File Watch stopped.")


if __name__ == "__main__":
    main()
