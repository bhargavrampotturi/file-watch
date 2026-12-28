# Day 1 · Understanding File Watch

**Bhargav · 15 December 2026 · Research and planning**

**Project target** 2 January 2027

[Daily log](daily.md) · [College lab asset and threat sheet](lab-assets.csv)

## What problem are we solving?

Imagine a lecturer saves the final marks in `results/marks.csv`. The next morning, the file has the same name and size, but one mark has changed from 72 to 92. A directory listing could miss that edit. File integrity monitoring (FIM) checks the current contents and paths against an approved record called a baseline.

A different digest tells us the bytes changed. To decide whether the edit was authorised, the lecturer needs to check the change request and account activity. File Watch cannot identify the editor from a digest or recover the original file from it.

Other places to use FIM include a web server's published pages, a company's application settings and a lab's shared course materials. Each owner should decide which changes deserve immediate review. A new submission in a student upload folder is routine. A new program in an exam folder deserves attention.

## How a check works

1. Select the files or folder to monitor. Agree with the owner on what belongs there and who may change it.
2. Scan the folder and its subfolders. Record each regular file's path, size and last modification time.
3. Read each file in chunks and calculate its SHA-256 digest, a 64-character hexadecimal fingerprint of its contents.
4. Save the trusted paths, hashes and creation time in SQLite outside the monitored folder. If the first scan fails, resolve the error before approving a baseline.
5. Run another scan later. A live event can also prompt a check. Match each current relative path to the original list.
6. Classify the result using the rules below. Keep the original baseline unchanged during routine checks.
7. In the planned alerting phase, record the time, path, result and relevant hashes. Ask the owner to review unexpected changes. Approve a replacement reference only after review.

```mermaid
flowchart TD
    A[Select trusted folder] --> B[Scan and hash files]
    B --> C[(Approved SQLite baseline)]
    D[Later scan or live event] --> E[Read current paths and hashes]
    C --> F[Compare by path and hash]
    E --> F
    F --> G[Report changes and access errors]
    G --> H[Log and alert for review]
```

| Observation | Result | Example |
| --- | --- | --- |
| Same path and hash | Unchanged | The marks file was opened and closed without an edit. |
| Same path, different hash | Modified | A mark changed from 72 to 92. |
| Current path only | Newly added | A second marks file appeared. |
| Original path confirmed absent | Deleted | The previous marks file was removed. |
| File or parent folder could not be read | Unverified | The scanner lost access to the results folder. |

A rename produces two path changes. The old name disappears and the new one appears. Skipping an unreadable folder and reporting all its contents as deleted would cause false alerts.

## Modules and responsibilities

| Part | Responsibility | Proposed tools |
| --- | --- | --- |
| Inventory | Find files recursively and collect metadata | Python, os, pathlib |
| Event monitor | Notice activity while the observer runs | Watchdog |
| Hashing | Calculate a digest without loading the entire file into memory | hashlib, SHA-256 |
| Baseline and storage | Associate an approved hash and time with each file | SQLite |
| Comparison | Match paths, compare hashes and separate errors | Python dictionaries and sets |
| Logging and alerts | Preserve findings and flag unexpected changes for review | Planned event records and terminal alerts |
| Optional dashboard | Show recent findings and counts | Flask |

The observer can notice a short-lived file between scans. A fresh scan can detect changes made while the observer was stopped. The diagram describes the intended design. The [current README](../README.md) lists the commands available today.

## Development plan

| Phase | Review milestone |
| --- | --- |
| 1. Research | Explain the marks example, the baseline and the limits of detection. |
| 2. Preparation | Draw the workflow, agree on responsibilities and prepare Kali Linux in VMware. |
| 3. Core modules | Test scanning, hashing, baseline creation, storage and comparison independently. |
| 4. Detection and logging | Demonstrate additions, edits and deletions with timestamped records and alerts. |
| 5. Integration | Repeat checks after a restart, test access failures and confirm the reference survives. |
| 6. Handover | Update GitHub, document results and rehearse the demonstration by 2 January 2027. |

## Cybersecurity fundamentals

Cybersecurity protects systems, accounts and information against misuse, disruption and damage. In a college lab, **confidentiality** means only authorised people can read marks. **Integrity** means marks remain accurate and unauthorised edits can be detected. **Availability** means staff can retrieve results when they need them.

| Domain | Example role | Lab responsibility |
| --- | --- | --- |
| Identity and access management | Access administrator | Grant lecturer permissions and disable expired accounts. |
| Network security | Network engineer | Separate student devices from administrative systems. |
| Endpoint security | System administrator | Patch lab computers and restrict software installation. |
| Application security | Application security engineer | Check whether the portal enforces access rules. |
| Security operations | SOC analyst | Review file alerts alongside sign-in records. |
| Incident response | Incident responder | Preserve evidence, contain the issue and coordinate recovery. |
| Risk and governance | Security manager | Set review priorities and assign owners. |

### Practical exercise

The [asset and threat sheet](lab-assets.csv) models a fictional college lab. The quantities and priorities are illustrative. Start with the lecturer account and marks file because misuse of either could affect a whole class. Then verify that the backup can restore a known-good copy.

**Date note.** The separate cybersecurity brief is labelled 15 December 2027. It is included here as a companion exercise. The FIM timeline starts on 15 December 2026.

## End-of-day explanation

> File Watch records what a trusted folder contains. On the next check, it uses paths to find additions and deletions, then compares SHA-256 hashes to find edits. If the scanner cannot read a file, it reports the uncertainty. The owner reviews the evidence to decide whether a change was expected.

## Reading

- [Wazuh · File integrity monitoring](https://documentation.wazuh.com/current/user-manual/capabilities/file-integrity/index.html)
- [NIST · Cybersecurity Framework functions](https://csrc.nist.gov/glossary/term/csf_function)
