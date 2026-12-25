"""The small gaps between the compiler and CPython. One section for each part."""

import asyncio
import functools
from dataclasses import dataclass


def boxed(value: object) -> object:
    return value


def failed_order(a: object, b: object) -> str:
    try:
        return str(a < b)
    except TypeError:
        return "TypeError"


# Part 1: calls


def half_power(n: int) -> float:
    return 2 ** n


def scaled(x: double) -> double:
    return x * 2


def calls() -> None:
    n = 3
    print("pow", pow(2, 5), pow(3, 4, 5), pow(n, 2), pow(2.0, 3), pow(2, n, 7), pow(2, -1))
    print("sign", pow(-3, 3, 5), pow(3, 4, -5), pow(3, 5, -3), pow(7, 0, 1), pow(3, -1, 7), pow(12345, 6789, 1000000007))
    for m in [0, 4]:
        try:
            print(pow(2, -1, m))
        except ValueError as e:
            print("ValueError", e)
    print("range", len(range(1, 10, 2)), len(range(0)), len(range(10, 0, -3)), len(range(5, 2)), len(range(n)), len(range(2, n)))
    xs: list[int] = []
    print("min", min(xs, default=3), max(xs, default=n), min([4, 2], default=0), max([4, 9, 1], default=0))
    print("key", max(["a", "bbb"], key=len, default="none"), min(xs, key=lambda x: -x, default=7))
    print("gen", max((x for x in xs), default=5), min((x * 2 for x in [3, 2]), default=5))
    words: list[str] = []
    print("none", min(words, default=None), max(xs, default=None), max({"a": 4}.values(), default=0), min(set(xs), default=8))
    n = -1
    low: float = 2 ** n
    print("power", low, half_power(n), scaled(2 ** n))


# Part 2: dicts and sets


def dicts() -> None:
    d = {"a": 1}
    d.update(b=2)
    d.update({"c": 3}, d=4)
    d.update([("k", 1), ("a", 9)])
    d.update((w, len(w)) for w in ["xx", "yyy"])
    d.update(zip(["p", "q"], [7, 8]))
    d.update()
    print("update", d)
    print("fromkeys", dict.fromkeys(["a", "b"], 0), dict.fromkeys("ab"), dict.fromkeys({3}, "x"), dict.fromkeys(range(2), 1.5))
    e: dict[str, int | None] = {"a": 1}
    print("setdefault", e.setdefault("z"), e.setdefault("a"), e, e.setdefault("w", 5))
    print("none", {None}, {None: 1}, {None: None}, {"a": None}, len({None, "a"}), None in {None, "b"}, {None: 1}[None])
    print("empty", {}.get("a"), {}.pop("a", 3), {}.get("a", "b"), dict().get("k"), "a" in {}, 1 in set(), len({}))
    print("views", d.keys(), {"x": 1}.values(), {"x": 1}.items(), {}.keys())
    view = {"x": "y"}.items()
    print("text", str({"x": 1}.keys()), f"{ {'x': 1}.keys() } {view} {view!r}", repr({1: 2.5}.values()), "{}".format({"k": 0}.items()))


def sets() -> None:
    s = {1}
    print("union", s.union({2}, {3}), sorted(s.union([5], {4}, (6,))), s.union(), s.intersection({1, 2}, [1]), {1, 2, 3}.difference([1], {3}))
    s.update([2], {3, 4})
    s.difference_update([1], [2])
    s.intersection_update({3, 9}, [3])
    print("update", s)
    f = frozenset([1, 2, 2])
    one = frozenset({7})
    print("frozen", len(f), one, frozenset(), 1 in f, sorted(f), f == {1, 2}, {1, 2} == f, one <= {7, 8}, one.isdisjoint(f))
    print("ops", one | {7}, {7} | one, one & {7}, one - {7}, one ^ set(), sorted(one | f), one.union([7]), one.copy())
    keyed = {frozenset({"a", "b"}): 1, frozenset({"c"}): 2}
    print("key", keyed[frozenset({"b", "a"})], frozenset({"c"}) in keyed, len({frozenset([1]), frozenset([1])}))
    kept = one
    one |= {8}
    print("inplace", kept, sorted(one), isinstance(boxed(kept), frozenset), isinstance(boxed({1}), frozenset), isinstance(boxed({1}), set))
    total = 0
    for item in frozenset(range(4)):
        total += item
    typed: frozenset[str] = frozenset("aab")
    print("loop", total, sorted(typed), str(frozenset(["z"])), boxed(one) == boxed({7, 8}), bool(frozenset()))


# Part 3: order methods


class Version:
    def __init__(self, major: int, minor: int) -> None:
        self.major = major
        self.minor = minor

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Version):
            return NotImplemented
        return (self.major, self.minor) < (other.major, other.minor)

    def __repr__(self) -> str:
        return f"v{self.major}.{self.minor}"


@functools.total_ordering
class Size:
    def __init__(self, n: int) -> None:
        self.n = n

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Size) and self.n == other.n

    def __hash__(self) -> int:
        return self.n

    def __lt__(self, other: Size) -> bool:
        return self.n < other.n


class Above:
    def __init__(self, n: int) -> None:
        self.n = n

    def __gt__(self, other: Version) -> bool:
        return self.n > other.major

    def __ge__(self, other: Version) -> bool:
        return self.n >= other.major


@dataclass(order=True)
class Card:
    rank: int
    suit: str = "x"


@dataclass(frozen=True, order=True)
class Point:
    x: double
    name: str


def orders() -> None:
    a, b, c = Version(1, 2), Version(1, 10), Version(0, 9)
    print("lt", a < b, b < a, a > b, b > a, a < a)
    print("sorted", sorted([a, b, c]), sorted([a, b, c], reverse=True), min(a, b), max([a, b, c]), min([b, c]))
    items = [b, a, c]
    items.sort()
    print("list", items, sorted([(1, b), (1, a), (0, b)]), (1, a) < (1, b), [a] < [b])
    print("key", sorted(["b", "a"], key=lambda w: Version(len(w), ord(w))), sorted({1: b, 0: a}.values()))
    print("object", boxed(a) < boxed(b), boxed(a) > boxed(b), sorted([boxed(b), boxed(a)]))
    print("fail", failed_order(a, 1), failed_order(1, a), failed_order(Card(1), a), failed_order("x", a))
    print("other", a < Above(2), a <= Above(1), a <= Above(0), Above(3) > a)
    s, t = Size(1), Size(2)
    print("total", s < t, s <= t, s > t, s >= t, s <= Size(1), s >= Size(1), max(s, t).n)
    print("card", Card(1) < Card(2), Card(1, "a") < Card(1, "b"), Card(2) >= Card(2), Card(3) <= Card(2), Card(1) > Card(0))
    print("cards", sorted([Card(2), Card(1, "z"), Card(1, "a")]), max(Card(4), Card(5)))
    print("point", Point(0.5, "a") < Point(0.5, "b"), Point(1.5, "a") > Point(0.5, "b"))


# Part 4: large integers


def mixed_hash(text: str) -> int:
    h = 7
    for mark in text:
        h = (h * 31 + ord(mark)) & 0x7FFFFFFF
    return h


def integers() -> None:
    a = 2000000000
    b = 1500000000
    print("mask", (a * 31 + b) & 0xFFFFFFFF, (a + a) & 0xFFFFFFFF, (a * a) & 0xFFFF, mixed_hash("hello world"))
    print("mask", 0xFFFFFFFF & (a + b), (a << 3) & 0xFFFFFFFF, (a * 3 - b * 7) & 0xFF)
    print("literal", 9223372036854775807, -9223372036854775808, 4294967296)


# Part 5: module level


def answer(n: int) -> int:
    return n + 1


TABLE = {"a": 1, "b": 2}
POPPED = TABLE.pop("a")
ANSWER = answer(41)
KEYS = sorted(TABLE.keys())
SMALL = min(3, 2)
LAST = KEYS[-1] + str(ANSWER)


async def limited() -> int:
    sem = asyncio.Semaphore(1)
    lock = asyncio.Lock()

    async def work(n: int) -> int:
        async with sem:
            await asyncio.sleep(0.001)
            async with lock:
                return n * 2

    found = await asyncio.gather(work(1), work(2), work(3))
    return sum(found)


def modules() -> None:
    print("module", POPPED, ANSWER, KEYS, SMALL, LAST, TABLE)
    print("captured", asyncio.run(limited()))


# Part 6: tuples


def pair_of(n: int) -> tuple[int, int]:
    return n, n + 1


def swap(pair: tuple[int, str]) -> tuple[str, int]:
    return pair[1], pair[0]


def spread(*values: int) -> object:
    return values


class Grid:
    def __init__(self) -> None:
        self.cells = {(0, 0): "a", (0, 1): "b"}
        self.last = (3, 4)
        self.seen: set[tuple[int, int]] = set()

    def at(self, x: int, y: int) -> str:
        return self.cells.get((x, y), "?")


def tuples() -> None:
    d = {(1, 2): "x"}
    print("key", (1, 2) in d, (2, 1) in d, d[1, 2], d.get((9, 9)), d, len({(1, 2), (1, 2)}), (1, 2.0) in {(1, 2)})
    print("text", ("b", 2), (1,), (), ("a", "b"), (1.5, None), [(1, 2)], [("a", 1)], {"k": (1, 2)}, ((1, 2), 3), ((1, 2), (3, 4)))
    print("equal", [1] == (1,), (1,) == [1], (1, 2) == (1, 2), (1, 2) == (1.0, 2.0), boxed([1]) == boxed((1,)), ("a", 1) == ("a", 1))
    print("text", str((1, 2)), f"{(1, 'a')} {('x',)!r}", repr(("q",)), "%s" % ((1, 2),), boxed((1, 2)))
    x, y = pair_of(3)
    print("call", x, y, pair_of(1), swap((1, "a")), sum(pair_of(5)), pair_of(2)[1], len(pair_of(0)), max(pair_of(7)))
    grid = Grid()
    grid.seen.add(grid.last)
    grid.seen.add((3, 4))
    print("class", grid.at(0, 1), grid.at(5, 5), grid.last, len(grid.seen), grid.seen, (3, 4) in grid.seen)
    pairs = [(2, "b"), (1, "a")]
    pairs.append((0, "z"))
    for n, word in pairs:
        print("pair", n, word)
    print("list", pairs, (1, "a") in pairs, pairs.index((1, "a")), sorted(pairs), pairs[0], pairs[-1][1], pairs.count((0, "z")))
    print("spread", spread(1, 2), spread(), tuple([1, 2]), tuple(n * 2 for n in range(2)), (1, 2) + (3,), (1, 2) * 2, (1, 2, 3)[1:])
    print("items", {"x": 1}.items() == {("x", 1)}, sorted({"x": 1, "y": 2}.items() - {("x", 1)}), {"x": 1}.items() & {("x", 1), ("z", 1)})
    print("items", sorted({"x": 1}.items() | {("y", 2)}), {"x": 1}.items() ^ {("x", 1)}, {"x": 1}.items().isdisjoint({("x", 2)}))
    print("items", list({"x": 1}.items()), set({"x": 1}.items()), [p for p in {"x": 1}.items()], dict([("a", 1)]), {"b": 2}.popitem())
    for i, pair in enumerate({"x": 1, "y": 2}.items()):
        print("entry", i, pair, pair[0])
    seen = {(1, 2)}
    left, right = seen.pop()
    seen.add((left, right))
    nested = {((1, 2), "a"): [(1, 2)]}
    print("nested", nested, ((1, 2), "a") in nested, {(1, "a"), (1, "a")} == {(1, "a")}, seen, {(1.0, 2.5), (0.5, 0)} == {(0.5, 0.0), (1, 2.5)})
    print("type", isinstance(boxed((1, 2)), tuple), isinstance(boxed([1]), tuple), isinstance(boxed((1, 2)), list), isinstance(boxed([1]), list))
    print("fail", failed_order([1], (1,)), failed_order((1, 2), (1, 3)), failed_order((1,), [1]))
    print("zip", list(zip([1, 2], ["a", "b"])), dict(zip("ab", [1, 2])), list(enumerate("ab")))
    print("star", (*pairs, (5, "e")), (*left_of(pairs), 1) < (3, 2), "a=b".partition("="), b"a=b".partition(b"="))
    print("least", min({"b": 2, "a": 1}.items()), max({"b": 2, "a": 1}.items(), default=("z", 0)), {"a": 1}.items() >= {("a", 1.0)})
    print("mixed", d.get((1.0, 2)), max(d, key=lambda k: len(d[k])), asyncio.run(together()))


def left_of(pairs: list[tuple[int, str]]) -> list[int]:
    return [n for n, _ in pairs]


async def doubled(n: int) -> int:
    return n * 2


async def named(n: int) -> str:
    return str(n)


async def together() -> str:
    same = await asyncio.gather(doubled(1), doubled(2))
    mixed = await asyncio.gather(doubled(1), named(2))
    return f"{same} {mixed} {mixed[0] + 1} {mixed[1] + 'x'}"


# Part 7: dataclass fields


@dataclass
class Reading:
    value: double = 1.5
    count: long = 5
    limit: double | None = None
    total: long | None = 7


@dataclass
class Six:
    a: double
    b: double
    c: double
    d: double
    e: double
    f: double


def fields() -> None:
    r = Reading()
    print("fields", r, Reading(2.25, 9, 0.5, None), r.value * 2, r.count + 1, r == Reading(), Reading(count=3).count)
    print("six", Six(1.0, 2.0, 3.0, 4.0, 5.0, 6.5))


# Part 8: untyped sequences


def failed_plus(a: object, b: object) -> str:
    try:
        return str(a + b)
    except TypeError:
        return "TypeError"


def sequences() -> None:
    xs = [1]
    xs.append(2)
    print("plus", boxed([1]) + [2], [0] + boxed([1]), boxed(["a"]) + ["b"], boxed(xs) + [3], boxed((1, "a")) + (2,), boxed(b"a") + b"b")
    print("times", boxed([1]) * 2, boxed(xs) * 2, 2 * boxed([0]), boxed((1, "a")) * 2, boxed(b"ab") * 2, boxed([1]) * 0, boxed("ab") * 2, boxed([1]) * -1)
    print("fail", failed_plus(xs, "ab"), failed_plus([1], (1,)), failed_plus((1,), [1]), failed_plus(b"a", [1]), failed_plus([1], {1: 2}), failed_plus([1], {1}))
    joined = boxed([1]) + [2]
    joined.append(3)
    print("grown", joined, boxed([1]), len(boxed([1]) + [2]))


def main(args: list[str]) -> None:
    calls()
    dicts()
    sets()
    orders()
    integers()
    modules()
    tuples()
    fields()
    sequences()
