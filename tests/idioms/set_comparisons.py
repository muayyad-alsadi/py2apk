def bump(log: list[str], tag: str, s: set[int]) -> set[int]:
    log.append(tag)
    return s


def main(args: list[str]) -> None:
    _ = args
    a = {1, 2}
    b = {1, 2, 3}
    c = {2, 3}
    e: set[int] = set()
    print("basic", a <= b, a < b, b >= a, b > a, a <= a, a < a)
    print("incomp", a <= c, a < c, a >= c, a > c, e <= a, e < a, e < e)
    print("inline", {1} <= set(), set() < {1}, e == set(), a != set())

    log: list[str] = []
    print("chain1", bump(log, "1", {1}) < bump(log, "2", {1, 2}) <= bump(log, "3", {1, 2}))
    print("log1", log)

    log2: list[str] = []
    print("chain2", bump(log2, "1", {1, 2}) < bump(log2, "2", {1}) <= bump(log2, "3", {1, 2, 3}))
    print("log2", log2)

    d = {"x": 1, "y": 2}
    print("keys", {"x"} < d.keys(), d.keys() >= {"x", "y"})
    print("not-mutated", len(a), len(b))
