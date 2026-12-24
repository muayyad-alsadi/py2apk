"""Order lists, tuples, and bytes, and sort them."""


def boxed(value: object) -> object:
    return value


def obj_long(value: long) -> object:
    return value


def obj_double(value: double) -> object:
    return value


def seen(log: list[str], tag: str, value: list[int]) -> list[int]:
    log.append(tag)
    return value


def orders(a: object, b: object) -> str:
    return f"{a < b} {a <= b} {a > b} {a >= b} | {b < a} {b <= a} {b > a} {b >= a}"


def int_lists(a: list[int], b: list[int]) -> str:
    return f"{a < b} {a <= b} {a > b} {a >= b}"


def pairs(a: tuple[int, str], b: tuple[int, str]) -> str:
    return f"{a < b} {a <= b} {a > b} {a >= b}"


def raw(a: bytes, b: bytes) -> str:
    return f"{a < b} {a <= b} {a > b} {a >= b}"


def failed(a: object, b: object) -> str:
    try:
        return str(a < b)
    except TypeError:
        return "TypeError"


def typed() -> None:
    print("equal", int_lists([1, 2], [1, 2]), int_lists([], []))
    print("prefix", int_lists([1], [1, 2]), int_lists([1, 2], [1]), int_lists([], [1]))
    print("item", int_lists([1, 3], [1, 2, 9]), int_lists([-1], [1]), int_lists([2], [10]))
    print("pair", pairs((1, "a"), (1, "b")), pairs((2, "a"), (1, "b")), pairs((1, "a"), (1, "a")))
    print("mixed", (1, "a") < (2, 3), (1, "a") < (1, "b"), (1, 2) < (1, 2, 0), (1,) < (2,))
    print("bytes", raw(b"a", b"b"), raw(b"\x80", b"\x7f"), raw(b"", b"a"), raw(b"ab", b"a"), raw(b"a", b"a"))
    print("nested", [[1], [2]] < [[1], [3]], [(1, "a")] < [(1, "b")], ([1], 2) < ([1], 3), [[1]] < [[1, 0]])
    print("words", ["a", "b"] < ["a", "c"], ["b"] > ["a", "z"], ["a"] >= ["a"], [b"a"] < [b"b"])
    grown = [1]
    grown.append(5)
    print("grown", grown < [1, 6], grown < [1, 5, 0], [1, 4] < grown, grown <= grown, grown > [1])
    print("slices", grown[1:] < [6], grown[:1] < grown, [1, 2, 3][1:] > [2], (1, 2, 3)[:2] < (1, 3))


def empties() -> None:
    xs = [1]
    t = (1,)
    print("empty", [] < [1], [1] < [], [] <= [], [1] > [], xs >= [], list() < xs)
    print("empty 2", () < (1,), (1,) < (), () >= (), t > (), tuple() < t)
    print("empty 3", [] == [1], xs == [], [] != xs, () == (1,), t != (), [] == [], list() == xs, tuple() == t)


def numbers() -> None:
    nan = float("nan")
    zero = 0.0
    print("numbers", [1] < [1.0], [1] <= [1.0], [1] < [1.5], [True] < [2], [1.5] > [True], [False] <= [0])
    print("nan", [nan] < [1.0], [nan] > [1.0], [1.0] < [nan], [1.0, nan] < [2.0, nan], [1.0, nan] <= [1.0, 2.0])
    print("zero", [zero] < [-zero], [-zero] < [zero], [zero] <= [-zero], [-zero] >= [zero])
    big: list[object] = [obj_long(9007199254740993)]
    near: list[object] = [obj_double(9007199254740992.0)]
    print("big", big > near, near > big, big <= near, near < big)


def untyped() -> None:
    print("object", orders([1, 2], [1, 3]), orders((1, "a"), (1, "a")), orders(b"\xff", b"\x01"))
    nothing = boxed(None)
    print("object 2", orders([1], [1, nothing]), orders([nothing, 1], [nothing, 2]), orders([{1}, 1], [{1}, 2]))
    print("object 3", orders(({1}, 1), ({1, 2}, 0)), orders(({1}, 1), ({2}, 0)), orders({1}, {1, 2}))
    print("object 4", orders([1, [2, (3, 4)]], [1, [2, (3, 5)]]), orders([], []), orders([], [0]))
    print("error", failed([1], "a"), failed([1], 1), failed([nothing], [1]), failed([nothing, 1], [nothing, 2]))
    print("error 2", failed(b"a", [97]), failed(b"a", "a"), failed({1}, [1]), failed([1], ["a"]), failed(None, None))
    print("error 3", failed((1, "a"), (1, 2)), failed((1, "a"), (2, 3)), failed({"a": 1}, {"a": 2}))


def flow(a: list[int], b: list[int]) -> None:
    log: list[str] = []
    print("chain", a < b < [9], a < b > a, a < b <= b, b < a < b, [1] < [2] < [3] > [2])
    print("chain 2", seen(log, "a", [1]) < seen(log, "b", [2]) < seen(log, "c", [3]))
    print("chain 3", seen(log, "d", [2]) < seen(log, "e", [1]) < seen(log, "f", [3]))
    print("log", log)
    if a < b:
        print("if")
    if not a > b and b > a or a == b:
        print("not")
    print("choice", "less" if a < b else "more", "less" if b < a else "more")
    count = [0]
    while count < [3]:
        count = [count[0] + 1]
    print("while", count[0])


def show(rows: list[tuple[int, str]]) -> str:
    return " ".join([f"{number}{name}" for number, name in rows])


def sorting() -> None:
    rows = [(2, "b"), (1, "z"), (2, "a"), (1, "a")]
    print("tuples", show(sorted(rows)), show(sorted(rows, reverse=True)))
    print("lists", sorted([[2, 1], [1, 5], [1], []]), sorted([["b"], ["a", "z"]], reverse=True))
    print("raw", sorted([b"b", b"\xff", b"a", b""]))
    print("bool", sorted([True, False, True]), sorted([True, False], reverse=True))
    mixed: list[object] = [2, 1.5, True, 0]
    print("object", sorted(mixed), sorted(mixed, reverse=True))
    held: list[object] = [[2], [1, 5], [1]]
    print("object 2", sorted(held))
    try:
        print(sorted([boxed(1), boxed("a")]))
    except TypeError:
        print("no order")
    rows.sort()
    print("sort", show(rows))
    rows.sort(key=lambda row: row[1])
    print("sort 2", show(rows))
    words = ["pear", "fig", "apple", "kiwi", "date"]
    print("key", sorted(words, key=lambda w: (-len(w), w)))
    print("key 2", sorted(words, key=lambda w: len(w) > 4), sorted(words, key=lambda w: [len(w), 0]))
    print("stable", sorted(words, key=len, reverse=True), sorted(words, key=lambda w: (len(w),), reverse=True))
    print("zero", sorted([0.0, -0.0]), sorted([-0.0, 0.0]), sorted([0.0, -0.0], reverse=True))
    print("zero key", sorted([1, 2, 3], key=lambda n: 0.0 if n == 1 else -0.0))


def views() -> None:
    d = {"b": 1, "c": 0, "a": 1}
    print("items", " ".join([f"{k}{v}" for k, v in sorted(d.items())]))
    print("items 2", " ".join([f"{k}{v}" for k, v in sorted(d.items(), key=lambda pair: pair[1])]))
    print("items 3", " ".join([f"{k}{v}" for k, v in sorted(d.items(), key=lambda pair: (-pair[1], pair[0]))]))
    names = {"x": "2", "a": "1"}
    for name, value in sorted(names.items(), reverse=True):
        print("names", name, value)
    pairs_of = d.items()
    for name, count in sorted(pairs_of):
        print("held", name, count)


def extremes() -> None:
    low = min([(2, "b"), (1, "z"), (1, "a")])
    high = max([(2, "b"), (1, "z"), (2, "c")])
    print("extreme", low[0], low[1], high[0], high[1])
    print("extreme 2", min([[2, 1], [1, 5]]), max([2, 1], [1, 5]), min(b"b", b"a"), max([b"\x7f", b"\x80"]))
    print("extreme 3", min([1, 2], [1]), max([True, False]), min(["b", "a"]))
    grown = [3]
    grown.append(1)
    held = [grown]
    held.append([1])
    print("extreme 4", max(grown, [9]), min(held), sorted(held), tuple(grown) < (4,), (*grown, 1) < (3, 2))


def many() -> None:
    nan = float("nan")
    rows = [(nan if n % 3 == 0 else float(n * 37 % 100), n) for n in range(100)]
    made = sorted(rows)
    print("many", len(made), len({row[1] for row in made}))
    plain = [(float(n * 37 % 100), n) for n in range(100)]
    print("many 2", [row[1] for row in sorted(plain)][:10], [row[1] for row in sorted(plain, reverse=True)][:5])


def marks(a: str, b: str) -> str:
    return f"{a < b} {a <= b} {a > b} {a >= b}"


def texts() -> None:
    face = "\U0001f600"
    other = "\U0001f601"
    last = "\uffff"
    print("text", marks(face, last), marks(last, face), marks(face, other), marks(face, face), marks("a", face))
    print("text 2", marks("x" + face, "x" + last), marks("a", "ab"), marks("", ""), marks("b", "a"))
    print("text 3", [ord(c) for c in sorted([face, last, "a", other])], [ord(c) for c in sorted([last, face], reverse=True)])
    print("text 4", [w == "a" + last for w in sorted(["a" + last, "a" + face, "a"], key=lambda w: w)])
    print("text 5", orders(face, last), min(face, last) == last, [face] > [last])


def main(args: list[str]) -> None:
    _ = args
    typed()
    empties()
    numbers()
    untyped()
    flow([1, 2], [1, 3])
    sorting()
    views()
    extremes()
    many()
    texts()
