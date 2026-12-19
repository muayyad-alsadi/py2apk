def main(args: list[str]) -> None:
    a = [1, 2]
    b = [*a, 3, *a]
    print(b, [*"ab", "c"], [0, *a])
    mixed = [1, "a", None, 2.5, [], {}]
    print(mixed, len(mixed))
    for m in mixed:
        print(m)
    d = {"x": [], "y": [1]}
    print(d, d["y"])
