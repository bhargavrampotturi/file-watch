# Daily work · December 2026

[Project setup](../README.md) · [Walkthrough](demo.md) · [Results](results.md)

| Date | Task | What to show |
| --- | --- | --- |
| 15 Dec | [Project research and cybersecurity basics](day-01.md) | Explain the marks example and review the [asset and threat sheet](lab-assets.csv). |
| 16 Dec | Study integrity risks | Explain the [lab examples](#lab-examples) and the difference between events and scheduled checks. |
| 17 Dec | Design the application | Follow the [workflow](#workflow) from folder selection to a result. |
| 18 Dec | Practise Python file handling | Run the [six exercises](../practice/README.md) and read the file again after deleting it. |
| 19 Dec | Learn os and pathlib | Run [scanner.py](../scanner.py) on a nested directory. Check names, extensions, sizes and modification times. |
| 20 Dec | Set up Git, a virtual environment and Watchdog | Follow the [setup](../README.md). Run [the hash demo](../demo_hashing.py) and the live event demo. |
| 21 Dec | Suggested practice | Compare the scanner output with `find "$folder" -type f` in the demo directory. |
| 22 Dec | Suggested practice | Compare a Python digest with `sha256sum` before and after changing one byte. |
| 23 Dec | Implement scanning, hashing and the JSON baseline | Run the [individual commands](demo.md#check-one-feature-at-a-time). Check that an existing JSON file cannot be overwritten. |
| 24 Dec | Design SQLite storage | Inspect [table relationships and sample queries](../sqlite_fim/README.md). Change a file and check that its original hash survives. |
| 25 Dec | Connect all four modules | Run [init and compare](demo.md) in separate processes. Verify saved paths, timestamps and hashes. |
| 26 Dec | Classify changes | Check all four categories and repeat with a blocked file. See [practical results](results.md). |
| 27 Dec | Detect additions | Add files in two nested folders, then compare twice. Each new path stays visible. |
| 28 Dec | Detect content edits | Keep the same name and length, change one byte, then inspect both hashes. Test multiple edits and a rename. |

The 21 and 22 December entries are practice suggestions. The three implementation assignments are grouped under 23 December.

## Project plan

Start with a small, known folder. Get a reliable inventory first, then hash its files and save a reference. Compare later scans with that reference. Investigate unexpected changes before creating a replacement. An automated alert channel and a dashboard are possible extensions. The current commands report to the terminal.

## Lab examples

| Asset | Possible issue | How to check |
| --- | --- | --- |
| Application configuration | An unexpected setting changes behaviour | Compare the original and current digests, then review the edit with the owner. |
| Reports directory | An unfamiliar file appears | Review newly added paths and their source. |
| Log file | A log disappears or access is denied | Distinguish confirmed absence from an incomplete read. |
| Reference database | Someone replaces the trusted record | Restrict writes and keep a separate protected backup. |

Integrity means being able to spot unexpected changes. Restricting access protects confidentiality. A recoverable backup helps keep files available. A digest alone cannot restore data.

## Workflow

```mermaid
flowchart TD
    A[Choose folder] --> B[Walk regular files]
    B --> C[Hash bytes and check metadata]
    C -->|init| D[Save metadata and approve hashes]
    D --> E[(SQLite)]
    E -->|Read active baseline| F[Match relative paths]
    C -->|compare| F
    F -->|Current only| G[Newly added]
    F -->|Both| H{Hashes match?}
    H -->|Yes| I[Unchanged]
    H -->|No| J[Modified]
    F -->|Baseline only| K{Absence confirmed?}
    K -->|Yes| L[Deleted]
    K -->|No| M[Unverified]
    C -->|Read error during comparison| M
```

A Watchdog observer listens for events while it is running. Its handlers print file creation, modification and deletion events. A periodic comparison can catch changes made while the observer was stopped. A short-lived file created and removed between two scans may only appear in live events. File Watch leaves scheduling to the operator.

The scanner yields one record at a time. The hashing function reads chunks so a large file does not have to fit in memory. The baseline module checks that the same file stayed stable during the read. On initialization, the SQLite callback saves the record and approves the matching hash. An incomplete initialization discards the staged database.

During comparison the path decides whether a file is new. For a shared path, the digest decides whether the bytes changed. SHA-256 mixes the input through repeated rounds, so a small edit typically changes many output bits. A matching digest is strong evidence of equal contents even if the modification time changed.
