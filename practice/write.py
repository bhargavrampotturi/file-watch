from sample import sample

try:
    with sample.open("r+", encoding="utf-8") as stream:
        stream.write("First scan\n")
        stream.truncate()
except FileNotFoundError:
    print("Run create.py first.")
except OSError as error:
    print(error)
