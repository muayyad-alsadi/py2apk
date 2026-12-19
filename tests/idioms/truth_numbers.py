def main(args: list[str]) -> None:
    for f in [0.0, 0.5]:
        print("t" if f else "f")
        if not f:
            print("zero")
    d = {"a": 1}
    if d:
        print("dict")
    s = {1}
    if s:
        print("set")
