from sample import sample

try:
    with sample.open("a", encoding="utf-8") as stream:
        stream.write("Second scan\n")
except OSError as error:
    print(error)
