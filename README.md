# File Watch

I built File Watch to check what changed in a folder since its last approved scan. It saves SHA-256 hashes in SQLite and compares them with the current files. The integrated Watchdog monitor checks live changes against the same reference and saves the results in SQLite.

[Integrated demo](docs/daily/31.md) · [Earlier exercises](docs/demo.md) · [Latest test results](docs/evidence/menu-tests.txt) · [SQLite design](sqlite_fim/README.md) · [Tests](tests/)

## Start the integrated application

On Kali Linux, use Python 3.10+ as a regular user. Clone into a separate folder to keep any earlier checkout intact.

```bash
git clone -b dec-31-integrated-fim https://github.com/bhargavrampotturi/file-watch.git file-watch-31
cd file-watch-31
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

SQLite initialises automatically. Choose **2** to select a folder, **3** to approve its contents once and **4** to watch. Press **Ctrl+C** during monitoring to return to the menu. Choose **5** to compare, **6** for event history or **7** to exit. Option **1** checks database setup again.

The default database is `run/fim.db` relative to the working directory. Keep it outside the monitored folder. Each database holds one approved root. Use `python main.py --db run/second.db` for a fresh baseline. Reopen the same database to restore the approved path and history. Monitoring resumes only when you choose **4**. If the database was moved inside the watched folder, close File Watch and move the database back outside before restarting. If the original folder became a symlink, restore the original directory before resuming.

[Two-terminal demo, screenshots, SQLite sample and review questions](docs/daily/31.md)

## Daily project reviews

**December 2026**

Open a task to see the question I worked on, the steps I followed and the result. The first three entries document design decisions. The practical entries include repeatable examples and captured results.

**Short walkthrough** · [What I set out to detect](docs/daily/15.md) → [How I saved the reference](docs/daily/25.md) → [Proof of a one-byte edit](docs/daily/28.md)

| Date | Task and walkthrough | Result |
| --- | --- | --- |
| 15 Dec | [Project scope](docs/daily/15.md) | Defined the changes a folder check should report. |
| 16 Dec | [Monitoring plan](docs/daily/16.md) | Selected live events and repeat scans for different situations. |
| 17 Dec | [System architecture](docs/daily/17.md) | Mapped the handoff from scanning to storage and comparison. |
| 18 Dec | [File operations](docs/daily/18.md) | Created, edited and deleted a test file, then handled a missing path. |
| 19 Dec | [Recursive scanning](docs/daily/19.md) | Found three files across three directory levels, including an empty CSV. |
| 20 Dec | [SHA-256 and live events](docs/daily/20.md) | Observed creation, modification and deletion in a live Watchdog session. |
| 21 Dec | [File scanning module](docs/daily/21.md) | Found four files across three levels. With one folder blocked, the scanner still listed three files and reported one error. |
| 22 Dec | [SHA-256 hashing module](docs/daily/22.md) | Verified repeat hashes, detected a one-byte edit and matched sha256sum on a large file. |
| 23 Dec | [JSON baseline creation](docs/daily/23.md) | Used the scanner and hasher to save three path and hash pairs outside the monitored folder. |
| 24 Dec | [SQLite storage](docs/daily/24.md) | Recorded three approved files and one later observation without replacing the baseline. |
| 25 Dec | [End-to-end integration](docs/daily/25.md) | Reopened the database in a second process and matched all three files. |
| 26 Dec | [Baseline comparison](docs/daily/26.md) | Produced all four change categories in one scan. |
| 27 Dec | [New file detection](docs/daily/27.md) | Detected 0, then 1, then 3 additions. A repeat check still found 3. |
| 28 Dec | [Modified file detection](docs/daily/28.md) | Detected two edits and classified a rename as one deletion and one addition. |
| 29 Dec | [Deleted file detection](docs/daily/29.md) | Detected two nested deletions and reported zero deletions when access to a folder was denied. |
| 30 Dec | [Real-time monitoring and event logging](docs/daily/30.md) | Recorded four file actions and retrieved all four after restarting the monitor. |
| 31 Dec | [Single application](docs/daily/31.md) | Verified four live changes and a fifth event after restart. |

Run the [six deletion checks](docs/demo_deletions.py) from this branch as a regular Linux user with `python3 docs/demo_deletions.py`. The demo uses a temporary folder and its own database.

## Optional command-line workflow on Kali Linux

Use Python 3.10 or newer and a regular user account. Run these commands in the same terminal. If you already have the project, start in your existing checkout.

```bash
git clone --branch dec-31-integrated-fim https://github.com/bhargavrampotturi/file-watch.git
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

A full comparison reports a rename as a deletion and an addition. Live monitoring can pair both paths in one move event. A timestamp change alone leaves the content hash unchanged. A change tells you what to investigate. It cannot identify who made it.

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
python -m sqlite_fim watch "$demo/files" "$demo/reference.db"
```

Use the temporary folder from the first example. Press Ctrl+C to stop the monitor. The event history stays in the database.

```bash
python -m sqlite_fim events "$demo/reference.db" --limit 20
python -m sqlite_fim compare "$demo/files" "$demo/reference.db"
```

See the [two-terminal walkthrough, workflow and screenshots](docs/daily/30.md). The earlier `monitor.py --demo` remains available for the original Watchdog exercise.
