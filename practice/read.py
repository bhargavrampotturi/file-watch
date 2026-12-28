from sample import sample

try:
    print(sample.read_text(encoding="utf-8"), end="")
except FileNotFoundError:
    print("No notes yet.")
except (OSError, UnicodeError) as error:
    print(error)
