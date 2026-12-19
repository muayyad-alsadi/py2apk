def main(args: list[str]) -> None:
    found = None
    best = None
    for x in ["a", "bb", "cc"]:
        if len(x) == 2 and found is None:
            found = x
        if best is None or len(x) > best:
            best = len(x)
    print(found, best)
