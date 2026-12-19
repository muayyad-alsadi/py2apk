def main(args: list[str]) -> None:
    for i, (a, b) in enumerate([(1, "x"), (2, "y")]):
        print(i, a, b)
    rows = {"k": (1, 2.5), "m": (3, 4.5)}
    for name, (n, f) in rows.items():
        print(name, n, f)
    for head, *tail in [[1, 2, 3], [4, 5, 6]]:
        print(head, tail)
    print([n for _a, (n, _f) in rows.items()])
    print([f"{k}{x}" for k, (x, _y) in rows.items()])
