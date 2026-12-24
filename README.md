# File Watch

List files recursively, compute SHA-256 file hashes with Python's hashlib and detect file creation, modification and deletion with Watchdog.

## Set up Kali Linux in VMware

Open a terminal inside Kali. Keep the project and demo files in your Kali home directory. Changes made on the host in a VMware shared folder may not trigger Linux file notifications.

Install the prerequisites if needed.

~~~sh
sudo apt update
sudo apt install git python3 python3-venv
~~~

Clone once using a GitHub account with access to this private repository. If you already have a copy, open its directory and skip the clone.

~~~sh
cd ~
git clone https://github.com/bhargavrampotturi/file-watch.git
cd file-watch
~~~

Create an isolated environment and install Watchdog. Run the activation command again whenever you open a new terminal in the project directory.

~~~sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
~~~

## Scan a directory on Kali

From the project folder, run a one-time inventory with Python 3.9 or later.
The scanner uses only the standard library. Run it as your normal user.

~~~sh
python3 scanner.py "$HOME/Documents"
python3 -m unittest -v test_scanner
~~~

For a repeatable demo, create a fresh folder with two files at different depths.

~~~sh
folder=$(mktemp -d)
mkdir -p "$folder/docs/reports"
printf 'hello' > "$folder/notes.txt"
printf 'id,status\n' > "$folder/docs/reports/results.csv"
python3 scanner.py "$folder"
~~~

Expect both absolute paths and the summary `Files found = 2 | Errors = 0`.
Each record includes the name, final extension, MIME type inferred from the
filename, size in bytes and UTC modification time. The scanner reads metadata
without opening file contents.

`os.walk` visits nested directories and `lstat` filters out special files
and symbolic links. Hidden regular files are included. To reuse the module,
iterate over `scan(directory, on_error)` from scanner.py. The callback receives
the affected path and exception.

The CLI reports access errors on stderr and keeps scanning accessible entries.
Exit code 0 means success, 1 means an incomplete inventory and 2 means invalid
input or startup failure. Run `python3 scanner.py "$folder/missing"` to try
a missing path.

## Run the demo and tests

~~~sh
python monitor.py --demo
python -m unittest -v
~~~

The demo creates an empty temporary file, writes abc and deletes it. Look for CREATED, MODIFIED, DELETED and PASS. The SHA-256 digest starts with e3b0c442 for the empty file and ba7816bf after the write. The tests also compare two identical files and then change one byte.

## Watch a file live

In the first terminal, start the monitor and leave it running.

~~~sh
mkdir -p ~/watch-demo
python monitor.py --watch ~/watch-demo
~~~

In a second Kali terminal, run these commands one at a time. The final command removes only the temporary file you just created.

~~~sh
cd ~/file-watch
source .venv/bin/activate
sample=$(mktemp ~/watch-demo/sample.XXXXXX)
python hashing.py "$sample"
printf abc > "$sample"
python hashing.py "$sample"
sha256sum "$sample"
rm -- "$sample"
~~~

Compare the second Python digest with sha256sum. They should match. Check the first terminal for each event, then press Ctrl+C to stop.

## How it works

- hashing.py reads 64 KiB blocks in binary mode and produces a 64-character hexadecimal digest.
- monitor.py runs a recursive Observer. The on_created, on_modified and on_deleted callbacks share a handler that skips directories and prints each file event.
- One save can generate multiple notifications. Editors that save by renaming a temporary file can generate move events outside these three callbacks.

## Check file integrity with SHA-256

Hashing turns a sequence of bytes into a fixed-size digest. SHA-256 pads the
input and mixes each 512-bit block into its internal state over 64 rounds.
Python's hashlib handles these steps. Feeding the same bytes in 64 KiB reads
keeps memory use bounded and gives the same 256-bit result as a single read.

Use the module independently with Python 3.9 or later. Watchdog is optional
for these commands.

~~~sh
python3 hashing.py README.md
python3 demo_hashing.py
python3 -m unittest -v test_hashing
~~~

The demo hashes a temporary file twice, changes `abc` to `abb` (one bit),
empties it and tries missing, empty and directory paths. The large change in
the digest after a one-bit edit illustrates the avalanche effect.

~~~text
BASELINE     ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad
UNCHANGED    ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad
CHANGED      715edf8ba8729420cd4d1ce85ed61954a9f531f8c548df728c407effe839296d
EMPTY        e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
SCAN FAILED  FileNotFoundError
SCAN FAILED  ValueError
SCAN FAILED  IsADirectoryError
~~~

Import the function from another module. Both strings and Path objects work.

~~~python
from hashing import sha256

def content_changed(path, trusted_digest):
    return sha256(path) != trusted_digest
~~~

Record the digest of a known-good file in protected storage. Compare later
scans against that baseline and approve changes before replacing it. A mismatch
detects changed bytes. Track renames, permissions and timestamps separately.
Use stable files or snapshots since concurrent writes can affect a read.
The function follows symlinks to regular files.

A failed scan raises an exception. Keep the baseline intact and report the
failure separately, as shown in [the demo](demo_hashing.py).

| Condition | Result |
| --- | --- |
| Empty file | Valid digest shown above |
| Missing file or denied access | FileNotFoundError or PermissionError |
| Directory | IsADirectoryError |
| Unsupported path type | TypeError |
| Empty path, embedded NUL or special file | ValueError |
| Read failure | OSError, with no partial digest |
| Unexpected hashing failure | HashingError with the original cause |

The command line reports failures on stderr, continues with remaining files
and exits with status 1 if any file failed. The hashing tests use a 32 MiB
binary file plus three trailing bytes to exercise the final short read.
They simulate permission denial, interrupted reads and a failing hash backend.

## Create a file integrity baseline

Start with a trusted, quiet directory. A baseline records what existed and
what each file contained at that time. From the project folder, run

~~~sh
python3 baseline.py "$HOME/Documents" baseline.json
python3 -m unittest -v test_baseline
~~~

Choose an existing input directory and an unused output filename outside it.
Keep the JSON private and protected from edits. The command refuses to
overwrite an existing reference. Use a fresh name for another scan.

The scanner visits regular files recursively, including hidden and empty files.
It skips symbolic links below the root and special files. The hashing module
streams each file through SHA-256. The command prints the digest and absolute
path. In JSON, `files` maps each absolute path to its digest. The remaining
fields record the root, algorithm, UTC creation time, completion flag and
errors by path. No database or Watchdog installation is required.

Exit code 0 means the scan completed. Code 1 means some entries failed and
the saved JSON has `complete: false`. Review `errors` and retry before trusting
that reference. Code 2 indicates invalid input or a root or output failure.
Discard unfinished output after a write failure. The scanner checks for file
changes during hashing, but a live directory walk is not an atomic snapshot.

For later checks, compare two complete scans of the same root using the
same algorithm. Paths appearing only in the newer map are additions. Paths
only in the original are deletions. A shared path with a different digest
indicates a content change. A rename appears as a deletion and an addition.

## SQLite integrity monitoring

[SQLite setup and examples](sqlite_fim/README.md) cover scan history, explicit baseline approval and content comparisons. Run `python -m sqlite_fim.demo sqlite_fim/run` from the repository root to try the three-file demo in a new directory. The existing JSON baseline workflow remains available.
