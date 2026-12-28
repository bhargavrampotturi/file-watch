# File Watch

File Watch answers a simple question. What changed in this folder since I recorded its original contents?

It saves file paths and SHA-256 hashes in SQLite. Each check reads that same reference, so a new file will still appear as new tomorrow. A separate Watchdog command prints live events while you work.

[Daily tasks](docs/daily.md) · [Full demo](docs/demo.md) · [Test results](docs/results.md) · [Database design](sqlite_fim/README.md)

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

## Check your own folder

Replace the example paths with your own. Run `init` once on a trusted, quiet folder and keep the database outside it. Give only trusted users write access to the database. The reference is tied to the original absolute directory.

```bash
python3 -m sqlite_fim init "$HOME/FIM_Demo" "$HOME/reference.db"
python3 -m sqlite_fim compare "$HOME/FIM_Demo" "$HOME/reference.db"
```

The scanner includes hidden and empty regular files. It skips symlinks below the root and special files. If a file changes during a read, retry the check. A directory walk cannot freeze all files at one instant.

## Live events and tests

Watchdog is needed for live events and the full test suite. In VMware, use a folder inside Kali because host shared folders can miss events.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python monitor.py --demo
```

To watch your own folder, run `python monitor.py --watch "$HOME/FIM_Demo"`. Edit a file in another terminal and press Ctrl+C to stop watching. This prints events. Run `compare` to verify contents.

## Where to look

| Path | Purpose |
| --- | --- |
| [scanner.py](scanner.py) | Walk subfolders and collect metadata |
| [hashing.py](hashing.py) | Read file bytes in 64 KiB blocks |
| [baseline.py](baseline.py) | Build a checked snapshot or export JSON |
| [sqlite_fim/](sqlite_fim/) | Create the SQLite reference and compare a fresh scan |
| [monitor.py](monitor.py) | Print live file events |
| [tests/](tests/) | Automated tests grouped by feature |
| [practice/](practice/) | Small file handling exercises |
| [docs/](docs/) | Daily work, examples and evidence |
