from math import e, pi, tau
from math import pi as PI


def add2(a: int, b: int) -> int:
    return a + b


def add3(a: int, b: int, c: int) -> int:
    return a + b + c


def add4(a: int, b: int, c: int, d: int) -> int:
    return a + b + c + d


def shadow_param(pi: int) -> int:
    return pi + 1


def shadow_local() -> int:
    e = 7
    return e * 2


class Counter:
    def __init__(self) -> None:
        self.hits: int = 0

    def bump(self, v: int) -> int:
        self.hits += 1
        return v


def main(args: list[str]) -> None:
    items = [2, 3, 4]
    other = [5, 6]

    # Mixed plain and starred print arguments
    print(0, *items, 9)
    print("n", *items, "end", sep="|")
    print(*items, *other)
    print(*items, sep=":", end="!\n")

    # Chained in / not in with side-effect middle operand
    counter = Counter()
    print(1 < counter.bump(2) in items, counter.hits)
    print(1 < counter.bump(9) not in items, counter.hits)
    print(5 < counter.bump(2) in items, counter.hits)
    print(0 < counter.bump(2) < 4 in items, counter.hits)

    # map with 2, 3, 4 lists and lambda
    print(list(map(add2, [1, 2, 3], [10, 20])))
    print(list(map(add3, [1, 2], [10, 20], [100, 200])))
    print(list(map(add4, [1, 2], [3, 4], [5, 6], [7, 8])))
    print(list(map(lambda x, y: x * 10 + y, [1, 2, 3], [4, 5, 6])))
    empty: list[int] = []
    print(list(map(add2, empty, [1, 2])))

    # filter(None, items)
    print(list(filter(None, [0, 1, 0, 2, 3])))
    print(list(filter(None, ["", "a", "", "bc"])))

    # from math import pi, e, tau + alias + shadowing
    print(round(pi, 4), round(e, 4), round(tau, 4), round(PI, 4))
    print(shadow_param(10), shadow_local())

    # dict(gen) and xs.extend(gen)
    pairs = dict((x, x * x) for x in [1, 2, 3])
    print(pairs[1], pairs[2], pairs[3])
    grown: list[int] = [10]
    grown.extend(x * 2 for x in [1, 2, 3])
    print(grown)
