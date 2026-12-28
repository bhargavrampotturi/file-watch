from sample import sample

try:
    sample.unlink()
    print("Deleted", sample.name)
except FileNotFoundError:
    print("Already missing.")
except OSError as error:
    print(error)
