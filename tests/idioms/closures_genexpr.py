"""Generator expressions and enumerate() as values, plus fused regressions."""

from __future__ import annotations

from collections.abc import Iterator


def make_doubled(items: list[int], factor: int) -> Iterator[int]:
    return (x * factor for x in items if x > 0)


def sum_iter(it: Iterator[int]) -> int:
    total = 0
    for v in it:
        total += v
    return total


class Log:
    entries: list[str]

    def __init__(self) -> None:
        self.entries = []

    def add(self, msg: str) -> None:
        self.entries.append(msg)


def eager_source(log: Log) -> list[int]:
    log.add("eager")
    return [1, 2]


def lazy_source(log: Log, x: int) -> list[int]:
    log.add(f"lazy:{x}")
    return [x * 10, x * 10 + 1]


def main(args: list[str]) -> None:
    items = [-1, 2, 3]
    g = (x * 2 for x in items)
    for v in g:
        print("g", v)

    for y in (x + 10 for x in items if x > 0):
        print("for-gen", y)

    r1 = make_doubled(items, 3)
    r2 = make_doubled(items, 5)
    print("r1", list(r1))
    print("r2", list(r2))

    print("arg", sum_iter((x * x for x in [1, 2, 3])))

    log = Log()
    nested = (
        y
        for x in eager_source(log)
        for y in lazy_source(log, x)
        if y % 2 == 1
    )
    print("before", ",".join(log.entries))
    out: list[int] = []
    for v in nested:
        out.append(v)
    print("after", ",".join(log.entries), out)

    words = ["a", "b", "c"]
    e1 = enumerate(words)
    for i, w in e1:
        print("e1", i, w)
    k = 10
    e2 = enumerate(words, start=k)
    for i, w in e2:
        print("e2", i, w)

    # Fused regressions stay working identically.
    for i, w in enumerate(words):
        print("fused-enum", i, w)
    print("fused-sum", sum(x * 2 for x in [1, 2, 3]))
    print("fused-any", any(x > 2 for x in [1, 2, 3]))
    print("fused-all", all(x > 0 for x in [1, 2, 3]))
    print("fused-min", min(x * 2 for x in [3, 1, 2]))
    print("fused-max", max(x * 2 for x in [3, 1, 2]))
    print("fused-sorted", sorted(x * 2 for x in [3, 1, 2]))
    print("fused-join", "-".join(str(x) for x in [1, 2, 3]))
    print("fused-list", list(x + 1 for x in [1, 2]))
    d = dict((w, len(w) + 1) for w in words)
    print("fused-dict", d["a"], d["c"])
    for a, b in zip([1, 2], ["x", "y"]):
        print("zip", a, b)
    print("map", list(map(str, [1, 2])))
    print("rev", list(reversed([1, 2, 3])))
    print("rng", list(range(3)))
