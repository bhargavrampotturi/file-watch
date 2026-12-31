"""Terminal formatting for both entry points."""


def report(result, root):
    for category, entries in result.items():
        print(f"{category} ({len(entries)})")
        for path in sorted(entries):
            print(f"  {str(path.relative_to(root))!r}")
            if category == "Modified":
                old, new = entries[path]
                print(f"    Baseline  {old}\n    Current   {new}")
            elif category == "Unverified":
                print(f"    {entries[path]}")
    return int(bool(result["Unverified"]))


def print_event(row):
    print(f"#{row['event_id']}  {row['timestamp']}  {row['event_type']:<8} "
          f"{row['detection_status']}  {row['file_path']!r}", flush=True)
    if row["previous_path"]:
        print(f"    From {row['previous_path']!r}", flush=True)
    print(f"    Check     {row['detail']}", flush=True)
    if (row["baseline_sha256"] and row["current_sha256"]
            and row["current_sha256"] != row["baseline_sha256"]):
        print(f"    Approved  {row['baseline_sha256']}\n    Current   {row['current_sha256']}", flush=True)
