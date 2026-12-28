from sample import sample

try:
    sample.parent.mkdir(exist_ok=True)
    sample.touch(exist_ok=False)
    print("Created", sample)
except FileExistsError:
    print("Already exists. Keeping its contents.")
except OSError as error:
    print(error)
