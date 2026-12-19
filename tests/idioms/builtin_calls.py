def main(args: list[str]) -> None:
    xs = [3, 1, 2]
    print(sum(xs), max(xs), min(xs), abs(-3), round(2.6))
    print(any(x > 2 for x in xs), all(x > 2 for x in xs))
    for a, b in zip(xs, ["a", "b", "c"]):
        print(a, b)
    for x in reversed(xs):
        print(x)
    print(max(1, 2), str(4) + "a", int("5") + 1, float("1.5"))
