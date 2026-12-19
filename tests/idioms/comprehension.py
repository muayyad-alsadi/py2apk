def main(args: list[str]) -> None:
    sq = {n: n * n for n in range(3)}
    print(sq[2])
    names = [p.upper() for p in ["a", "b"] if p != "a"]
    print(names[0], sum(x for x in range(4)), len([y for x in [[1, 2], [3]] for y in x]))
    print(sorted([3, 1, 2])[0], sorted(["b", "a"], reverse=True)[0])
