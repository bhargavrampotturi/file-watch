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
