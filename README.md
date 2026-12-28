# File Watch

I built File Watch to check what changed in a folder since its last approved scan. It saves SHA-256 hashes in SQLite and compares them with the current files. A separate Watchdog command prints live events.

[Full demo](docs/demo.md) · [Test results and screenshots](docs/results.md) · [SQLite design](sqlite_fim/README.md) · [Tests](tests/)

## Project log · December 2026

| Date | Task | What I did |
| --- | --- | --- |
| 15 Dec | Project scope | Defined which changes to track and how to check a folder against a trusted reference. |
| 16 Dec | Monitoring plan | Chose live events for immediate visibility and repeat scans to catch changes made while the watcher was offline. |
| 17 Dec | Architecture | Mapped how the [scanner, hashing module and database](docs/demo.md#workflow) work together. |
| 18 Dec | File operations | Tested creating, reading, editing and deleting files, including what happens when a file is missing. |
| 19 Dec | Directory traversal | Used [os.walk and pathlib](scanner.py) to find nested files and collect names, sizes, extensions and modification times. |
| 20 Dec | Hashing and live events | Set up the Python environment, checked how a one-byte edit changes a [digest](demo_hashing.py) and tested [Watchdog events](monitor.py). |
| 23 Dec | Reusable modules | Connected the [scanner](scanner.py) and [SHA-256 function](hashing.py) to create a [JSON baseline](baseline.py). |
| 24 Dec | SQLite storage | Linked each file to its hash history and approved baseline in the [database schema](sqlite_fim/schema.sql). |
| 25 Dec | Integration | Connected scanning, hashing and storage in [one application](sqlite_fim/__main__.py). Verified that a new process could read the saved baseline. |
| 26 Dec | Change detection | [Compared current paths and hashes](sqlite_fim/fim_db.py) with the original records. Kept unreadable files separate from deletions. |
| 27 Dec | New files | Added files in nested folders and confirmed they stayed visible on repeated scans. |
| 28 Dec | Modified files | Displayed both hashes for each edit. Tested one-byte changes, multiple edits and [renames](tests/test_comparison.py). |

## Try it on Kali Linux

Use Python 3.10 or newer and a regular user account. Run these commands in the same terminal. If you already have the project, start in your existing checkout.

```bash
git clone https://github.com/bhargavrampotturi/file-watch.git
cd file-watch
```

Start with two files in a temporary folder. The integrity check uses the Python standard library.

```bash
demo=$(mktemp -d)
mkdir -p "$demo/files/docs"
printf abc > "$demo/files/docs/notes.txt"
touch "$demo/files/empty.txt"

python3 -m sqlite_fim init "$demo/files" "$demo/reference.db"
python3 -m sqlite_fim compare "$demo/files" "$demo/reference.db"
```

The first check should show two unchanged files. Now change one byte in the notes and add a file.

```bash
printf abd > "$demo/files/docs/notes.txt"
touch "$demo/files/today.txt"
python3 -m sqlite_fim compare "$demo/files" "$demo/reference.db"
```

Look for `docs/notes.txt` under **Modified** with both hashes, `today.txt` under **Newly added**, and `empty.txt` under **Unchanged**. Run the last command again. The results should stay the same.

| Result | What happened |
| --- | --- |
| Unchanged | Same path and same content hash |
| Modified | Same path, different content hash |
| Newly added | Only the current scan has this path |
| Deleted | A previously recorded path is confirmed missing |
| Unverified | A read failed or the scanner could not confirm what happened |

A rename shows up as a deletion and an addition. A timestamp change alone leaves the content hash unchanged. A change tells you what to investigate. It cannot identify who made it.

### Check your own folder

Replace the example paths with your own. Run `init` once on a trusted, quiet folder and keep the database outside it. Give only trusted users write access to the database. The reference is tied to the original absolute directory.

```bash
python3 -m sqlite_fim init "$HOME/FIM_Demo" "$HOME/reference.db"
python3 -m sqlite_fim compare "$HOME/FIM_Demo" "$HOME/reference.db"
```

The scanner includes hidden and empty regular files. It skips symlinks below the root and special files. If a file changes during a read, retry the check. A directory walk cannot freeze all files at one instant.

### Live events and tests

Watchdog is needed for live events and the full test suite. In VMware, use a folder inside Kali because host shared folders can miss events.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python monitor.py --demo
```

To watch your own folder, run `python monitor.py --watch "$HOME/FIM_Demo"`. Edit a file in another terminal and press Ctrl+C to stop watching. This prints events. Run `compare` to verify contents.
