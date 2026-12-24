"""Compare numbers by exact value, in objects, in containers, and as keys."""

from dataclasses import dataclass


@dataclass
class P:
    x: object


@dataclass
class Q:
    n: int | None
    d: float


def boxed(value: object) -> object:
    return value


def obj_long(value: long) -> object:
    return value


def obj_double(value: double) -> object:
    return value


def seen(log: list[str], tag: str, value: object) -> object:
    log.append(tag)
    return value


def orders(a: object, b: object) -> str:
    return f"{a == b} {a != b} {a < b} {a <= b} {a > b} {a >= b}"


def typed_orders(a: long, b: double) -> str:
    left = f"{a == b} {a != b} {a < b} {a <= b} {a > b} {a >= b}"
    return left + f" | {b == a} {b != a} {b < a} {b <= a} {b > a} {b >= a}"


def float_orders(a: int, b: float) -> str:
    left = f"{a == b} {a != b} {a < b} {a <= b} {a > b} {a >= b}"
    return left + f" | {b == a} {b != a} {b < a} {b <= a} {b > a} {b >= a}"


def objects() -> None:
    one: object = 1
    real: object = 1.0
    yes: object = True
    print("one", one == real, real == one, one != real, yes == 1, yes == 1.0, one == yes)
    print("no", one == boxed("1"), one == boxed(None), boxed(None) == boxed(None), boxed("a") == boxed("a"))
    print("tenth", boxed(0.1) == obj_double(0.1), obj_double(0.1) == boxed(0.1), 0.1 == obj_double(0.1))
    print("big float", boxed(1e11) == obj_double(1e11), boxed(1e11) == obj_long(100000000000))
    a = boxed([1])
    b = boxed([1.0])
    print("list", a == b, a == boxed([1]), a == boxed([2]), a != b, a == boxed([1, 1]))
    c = boxed((1, 2))
    print("tuple", c == boxed((1, 2)), c == boxed((1.0, 2.0)), c == boxed((1, 3)))
    d = boxed(b"a")
    print("bytes", d == boxed(b"a"), d == boxed(b"b"), d == boxed([97]))
    e = boxed({"k": [1, {"z": 2}]})
    print("nested", e == boxed({"k": [1.0, {"z": 2.0}]}), e == boxed({"k": [1, {"z": 3}]}))
    f = boxed({1, 2})
    print("set", f == boxed({1.0, 2.0}), f == boxed({1, 3}), f == boxed({1}))


def edges() -> None:
    zero: double = 0.0
    inf = float("inf")
    nan = float("nan")
    wholes: list[object] = [obj_long(9007199254740992), obj_long(9007199254740993)]
    wholes.append(obj_long(9223372036854775807))
    wholes.append(obj_long(-9223372036854775808))
    wholes.append(boxed(0))
    wholes.append(boxed(True))
    reals: list[object] = [obj_double(9007199254740992.0), obj_double(9223372036854775808.0)]
    reals.append(obj_double(-9223372036854775808.0))
    reals.append(obj_double(-zero))
    reals.append(obj_double(1.5))
    reals.append(obj_double(-1.5))
    reals.append(boxed(1.0))
    reals.append(boxed(inf))
    reals.append(boxed(-inf))
    reals.append(boxed(nan))
    for i in range(len(wholes)):
        for j in range(len(reals)):
            print("edge", i, j, orders(wholes[i], reals[j]), orders(reals[j], wholes[i]))
        for k in range(len(wholes)):
            print("whole", i, k, orders(wholes[i], wholes[k]))
    for i in range(len(reals)):
        print("real", i, orders(reals[i], boxed(nan)), orders(reals[i], obj_double(1.5)))
    print("zero", orders(boxed(-0.0), boxed(0.0)), orders(obj_double(-zero), boxed(0)))


def typed() -> None:
    print("typed 1", typed_orders(9007199254740993, 9007199254740992.0))
    print("typed 2", typed_orders(9223372036854775807, 9223372036854775808.0))
    print("typed 3", typed_orders(-9223372036854775808, -9223372036854775808.0))
    print("typed 4", typed_orders(1, 1.5), typed_orders(-1, -1.5), typed_orders(2, 2.0))
    print("typed 5", typed_orders(1, float("nan")), typed_orders(1, float("inf")))
    print("typed 6", float_orders(16777217, 16777216.0), float_orders(3, 3.0))
    print("typed 7", float_orders(1, float("nan")), float_orders(1, float("-inf")))


def dataclasses() -> None:
    print("data", P(1) == P(1.0), P([1]) == P([1]), P(1) != P(2), P(True) == P(1))
    print("data 2", P({"a": (1, 2)}) == P({"a": (1, 2.0)}), P(b"x") == P(b"x"))
    print("data 3", Q(1, 0.0) == Q(1, -0.0), Q(None, 1.0) == Q(None, 1.0), Q(None, 1.0) == Q(1, 1.0))


def optional(n: int | None, x: float | None, flag: bool | None) -> str:
    numbers = f"{n == 1} {n == 1.0} {1.0 == n} {n != 1.5} {x == 1} {x == 1.0} {x != 2}"
    return numbers + f" {n == x} {flag == 1} {flag == True} {n == None} {x != None}"  # noqa: E711, E712


def chains() -> None:
    log: list[str] = []
    a: object = 1
    b: object = 1.0
    print("chain", a == b == 1, a == b == 2, 1 == a == b, a != b != 1, a == 1 != 2.0)
    print("chain 2", seen(log, "a", 1) == seen(log, "b", 1.0) == seen(log, "c", True))
    print("chain 3", seen(log, "d", 1) == seen(log, "e", 2) == seen(log, "f", 2))
    print("chain 4", seen(log, "g", 1) < seen(log, "h", 1.5) < seen(log, "i", 2))
    print("chain 5", seen(log, "j", 1) != seen(log, "k", 1.0) != seen(log, "l", 2))
    print("log", log)
    n: int | None = 1
    m: long = 9007199254740993
    d: double = 9007199254740992.0
    print("chain 6", n == a == 1, 1 == n == 1.0, m == d == 9007199254740992, d < m < d)
    print("chain 7", None == boxed(None) == boxed(None), "a" == boxed("a") == "a")  # noqa: E711


def typed_lists() -> None:
    whole = [1, 2]
    real = [1.0, 2.0]
    print("lists", whole == real, real == whole, whole != real, [1, 2] == [1.0, 2.5])
    zero = [0.0]
    minus = [-0.0]
    print("lists 2", zero == minus, zero != minus)
    mixed: list[object] = [1, "a", 2.0]
    other: list[object] = [1.0, "a", 2]
    print("lists 3", mixed == other, [[1, 2], [3]] == [[1, 2], [3]], [[0.0]] == [[-0.0]])
    maps = [{"a": [1]}]
    print("lists 4", maps == [{"a": [1]}], maps == [{"a": [2]}], (1, 2.0) == (1.0, 2), (1, "a") == (1.0, "a"))
    nan = float("nan")
    print("lists 5", [nan] == [float("nan")], {1: 0.0} == {1: -0.0})


def lookups() -> None:
    xs: list[object] = [1, "a", 2.5]
    print("index", xs.index(1.0), xs.index("a"), xs.count(True), 1.0 in xs, True in xs, 3 in xs)
    xs.remove(1.0)
    print("remove", len(xs), 1 in xs)
    ys = [1, 2, 1]
    print("typed index", ys.index(2.0), ys.count(1.0), 2.0 in ys, 1.5 in ys)
    ys.remove(1.0)
    print("typed remove", ys)
    print("in", 1.0 in {1}, 1.5 in {1}, 1.0 in {1: 7}, 1 in {1.0}, True in {1}, 2 in {2.5: 1})
    d: dict[object, object] = {1: "a", "k": "b", 2.5: "c"}
    print("dict", d[1.0], d[True], d.get(1.0), d.get(2), d.get(2.0, "z"), d.get(1.0, "z"))
    d[1.0] = "new"
    d[2.5] = "c2"
    print("dict 2", len(d), list(d.keys()), d[1], d.setdefault(1.0, "no"), d.setdefault(7, "yes"))
    print("dict 3", d.pop(7.0), d.pop(9, "gone"), d.pop(1.0), 1 in d, len(d))
    try:
        print(d[4.0])
    except KeyError as error:
        print("missing", error)
    t = {1: 7, 2: 8}
    print("typed dict", t.get(1.0), t.get(1.5), t[2.0], t.get(2.0, 0), t[True])
    wide: dict[double, int] = {0.1: 1, 2.0: 2}
    small = 0.1
    print("wide dict", wide[0.1], wide[small], wide[2], wide.get(3), small in wide)
    big: set[double] = {9007199254740992.0}
    n: long = 9007199254740993
    print("big set", n in big, n - 1 in big, n - 1 in {boxed(1), obj_double(9007199254740992.0)})
    value: object = 1.5
    print("object key", value in {1}, value in {1: 2}, t.get(value), boxed(1.0) in t)
    zero = {0: "z"}
    print("zero key", zero[-0.0], -0.0 in {0}, 0 in {-0.0}, False in zero)


def inserts() -> None:
    s: set[object] = {1, 1.0, True}
    print("set", len(s), s)
    s.add(1.0)
    s.add(2)
    s.add(2.0)
    s.discard(1.0)
    print("set 2", len(s), s)
    s.update([2.0, 3.0, 3])
    print("set 3", len(s), s == {2, 3}, s >= {2.0}, s.issubset([2, 3.0, 4]), s.isdisjoint([3]))
    other: set[object] = {3, 4.0}
    print("set 4", len(s | other), len(s & other), len(s - other), len(s ^ other), len(s.union(other)))
    s |= other
    print("set 5", len(s))
    s -= {4, "x"}
    print("set 6", len(s), 4.0 in s)
    s.remove(3)
    print("set 7", s)
    made: list[object] = [1, 1.0, "a", True]
    print("set 8", len({item for item in made}), len({item: 1 for item in made}), len(set(made)))
    a: dict[object, object] = {1: "a"}
    b: dict[object, object] = {1.0: "b", 2: "c"}
    c: dict[object, object] = {1: "x", 1.0: "y", "z": 0}
    print("merge", a | b, {**a, **b}, c)
    a.update(b)
    print("merge 2", a)
    more: dict[object, object] = {True: "t", "q": 1}
    a |= more
    print("merge 3", a)
    print("equal", {1} == {1.0}, {1} != {1.0}, {1: "a"} == {1.0: "a"}, {1: "a"} == {1.0: "b"})
    print("order", boxed({1}) <= boxed({1.0, 2}), boxed({1, 2}) > boxed({1.0}), boxed({1}) < boxed({1.0}))


def powers(base: object, exponent: object) -> object:
    return base**exponent


def long_square(n: int) -> long:
    return n * n


def take(n: long) -> long:
    return n


@dataclass
class Holder:
    total: long
    mask: long = 1 << 40


def widths() -> None:
    print("power", 2**31, 2**40, 2**62, (-2) ** 40, 1 << 40, 1 << 31, 2**0, (-3) ** 3)
    print("power 2", 2**31 - 1, 2**64 // 2**32, -(2**63), 2**63 - 1, (1 << 32) - 1, 7 & 2**40 - 1)
    c: int = 2**3
    top: int = 2**31 - 1
    xs = [0, 1, 2, 3, 4]
    print("int", c, xs[2**2], top, 2.0**3, 2**-1)
    n = 100000
    x: long = n * n
    print("long", x, long_square(n), take(n * n), Holder(n * n + 1), Holder(-(n * n)).total)
    y: long = n * n // 7 + n * n % 7 - (n << 20)
    print("long 2", y, x + n * n, x - n * n * 3)
    y += n * n
    items: list[long] = [n * n, 1]
    items.append(n * n + n)
    z: long = n * n if n > 1 else 0
    print("long 3", y, items, z, take(n**3), take(~(n * n)))
    big = 2**40
    shifted = 1 << 33
    print("local", big, big + n, shifted | 1)
    print("untyped", powers(2, 3), powers(3, 39), powers(2.0, 3), powers(2, -1), powers(True, 2), powers(0, 0))
    for zero in (0, 0.0):
        try:
            print(powers(zero, -1))
        except ZeroDivisionError:
            print("zero power")


def main(args: list[str]) -> None:
    _ = args
    objects()
    edges()
    typed()
    dataclasses()
    print("optional", optional(1, 1.0, True), "|", optional(None, None, None), "|", optional(2, 2.5, False))
    chains()
    typed_lists()
    lookups()
    inserts()
    widths()
