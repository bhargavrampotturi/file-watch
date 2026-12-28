# File handling

Run these from the project root. The scripts share a disposable file at
`practice/sandbox/notes.txt`. Keep personal notes elsewhere.

```bash
python3 practice/create.py
python3 practice/write.py
python3 practice/update.py
python3 practice/read.py
python3 practice/exists.py
python3 practice/delete.py
python3 practice/exists.py
```

Create refuses an existing file. Write replaces the contents of an existing
file. Update appends a second line. Read prints both lines. The existence
check changes from “File exists” to “File missing” after deletion.
Run read again to see how a missing file is handled.
