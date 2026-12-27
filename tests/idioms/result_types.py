"""Functions with no return type: the compiler finds the type of each result."""

from __future__ import annotations


def text(s: str):
    return s.capitalize() + s.zfill(6) + s.removeprefix("a") + repr(s)


def tests(s: str):
    return s.startswith("a") and not s.isdigit()


def places(s: str, xs: list[int]):
    return s.find("b") + s.count("a") + xs.index(2) + xs.count(1)


def parts(s: str):
    return s.partition(" ")


def lines(s: str):
    return s.splitlines()


def coded(s: str):
    return s.encode("utf-8")


def decoded(data: bytes):
    return data.decode("utf-8")


def copied(xs: list[int]):
    return xs.copy()


def fixed(xs: list[int]):
    return tuple(xs)


def rounded(value: float):
    return round(value)


def digits(value: float):
    return round(value, 2)


def divided(a: int, b: int):
    return divmod(a, b)


def found(d: dict[str, int], name: str):
    return d.get(name)


def last(d: dict[str, int]):
    return d.popitem()


def joined(a: set[int], b: list[int]):
    return a.union(b)


class Names:
    def __init__(self, line: str) -> None:
        self.size = line.count(" ")
        self.first = line.partition(" ")[0]


def main(args: list[str]) -> None:
    xs = [1, 2, 1]
    print(text("a b"), tests("a b"), places("a b", xs))
    print(parts("a b"), lines("a\nb"), decoded(coded("é")))
    made = copied(xs)
    made.append(5)
    print(made, xs, fixed(xs))
    print(rounded(2.6), digits(2.567), divided(7, 2))
    d = {"k": 1}
    print(found(d, "k"), found(d, "z"), last(d), len(d))
    print(sorted(joined({1, 2}, [3])))
    names = Names("one two three")
    print(names.size, names.first)
