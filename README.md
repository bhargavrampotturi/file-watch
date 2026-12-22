# File Watch
Practical assignment · 20 December 2026

## Run the demonstration
Use Python 3.12 from the project folder. On Windows replace the activation line with `.venv\Scripts\Activate.ps1` in PowerShell.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python monitor.py --demo
python hashing.py hashing.py requirements.txt
python -m unittest -v
```

The demo creates an empty temporary file, writes abc and deletes the file. Expect CREATED, MODIFIED and DELETED followed by PASS. It waits up to five seconds per event. The empty digest begins with e3b0c442 and the edited digest begins with ba7816bf. The tests also compare two identical files and then change one byte.

## Explain the code
- hashing.py reads binary data in 64 KiB blocks. Each update feeds the next block into hashlib.sha256(). The final hexdigest contains 64 hexadecimal digits. File names do not affect it.
- monitor.py schedules a recursive Observer. Watchdog calls on_created, on_modified and on_deleted. All three use record to skip directories, print the event and signal the waiting demo. One save can trigger multiple notifications.
- For live monitoring run `python monitor.py --watch .` and create, edit and delete a disposable file in that folder from another terminal. Ctrl+C stops and joins the observer. Editors that replace files via rename may generate move events outside these three callbacks.
