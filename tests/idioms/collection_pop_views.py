"""``dict.popitem``, ``set.pop``, and the set operators on ``dict.keys()``."""

from collections.abc import Iterator


class Store:
    def __init__(self) -> None:
        d = {"a": 1, "b": 2}
        self.pair = d.popitem()
        self.item = {"only"}.pop()
        self.apart = {"a"}.isdisjoint({"b"})
        self.view_apart = d.keys().isdisjoint(["z"])
        self.more = d.keys() | {"q"}
        self.names = {"a", "b", "c"}

    def cut(self, d: dict[str, int]) -> None:
        self.names -= d.keys()


def boxed(value: object) -> object:
    return value


def letters() -> Iterator[str]:
    yield "x"
    yield "a"


def pop_pairs() -> None:
    d: dict[str, int] = {"a": 1, "b": 2, "c": 3}
    d["a"] = 9
    key, value = d.popitem()
    print("mixed", key, value + 1, len(d), sorted(d))
    pair = d.popitem()
    print("pair", pair[0].upper(), pair[1] * 2, pair == ("b", 2))
    print("inline", d.popitem()[1], d)
    numbers: dict[int, int] = {1: 10, 2: 20}
    whole: tuple[int, int] = numbers.popitem()
    print("ints", whole[0] + whole[1], sum(whole), numbers)
    words: dict[str, str] = {"k": "v", "x": "y"}
    left, right = words.popitem()
    print("texts", left + right, words)
    wide: dict[int, double] = {1: 0.5}
    first, second = wide.popitem()
    print("wide", first, second * 2, len(wide))
    lists: dict[str, list[int]] = {"n": [1, 2]}
    name, items = lists.popitem()
    print("lists", name, len(items), items[1])
    nones: dict[object, object] = {"a": 1}
    nones[None] = None
    empty_key, empty_value = nones.popitem()
    print("none", empty_key is None, empty_value is None, len(nones))
    many = {n: str(n) for n in range(5)}
    text = ""
    while many:
        number, word = many.popitem()
        text += f"{number}{word} "
    print("loop", text, many)
    plain = {"a": 1, "b": 2}
    plain.popitem()
    print("statement", plain)
    try:
        d.popitem()
    except KeyError as e:
        print("empty", e, repr(e))


def pop_items() -> None:
    nones: set[str | None] = {None}
    print("one", {7}.pop() + 1, {1.5}.pop() * 2, {"s"}.pop() + "!", nones.pop() is None)
    s = {"a", "b", "c"}
    found: list[str] = []
    while s:
        found.append(s.pop())
    print("all", sorted(found), len(s), s)
    pairs = {(1, 2)}
    left, right = pairs.pop()
    print("tuple", left + right)
    numbers = {4, 5}
    numbers.pop()
    print("statement", len(numbers))
    try:
        s.pop()
    except KeyError as e:
        print("empty", e, repr(e))


def key_operators() -> None:
    d = {"a": 1, "b": 2}
    e = {"b": 3, "c": 4}
    s = {"b", "z"}
    print("or", sorted(d.keys() | s), sorted(s | d.keys()), sorted(d.keys() | e.keys()))
    print("and", sorted(d.keys() & s), sorted(s & d.keys()), sorted(d.keys() & e.keys()))
    print("sub", sorted(d.keys() - s), sorted(s - d.keys()), sorted(d.keys() - e.keys()))
    print("xor", sorted(d.keys() ^ s), sorted(s ^ d.keys()), sorted(d.keys() ^ e.keys()))
    print("empty", sorted(d.keys() | set()), sorted(set() | d.keys()), d.keys() & set())
    print("empty", sorted(d.keys() - set()), set() - d.keys(), sorted(set() ^ d.keys()))
    print("sets", s - set() == s, set() | s == s, s & set(), sorted(set() ^ s))
    print("list", sorted(d.keys() | ["b", "x"]), sorted(["b", "x"] - d.keys()))
    print("list", sorted(d.keys() & ["b", "b"]), sorted(["a", "a", "q"] ^ d.keys()))
    print("others", sorted(d.keys() - ("a",)), sorted(d.keys() | e), sorted(e - d.keys()))
    print("others", sorted(d.keys() & "ab"), sorted(d.keys() ^ letters()), sorted(d.keys() - []))
    print("values", sorted({"k": "a"}.values() | d.keys()), sorted(d.keys() - {"k": "a"}.values()))
    made = d.keys() | s
    made.add("new")
    made.remove("a")
    print("new", sorted(made), d)
    view = d.keys()
    d["late"] = 5
    print("live", len(view), "late" in view, sorted(view - {"a"}), view == {"a", "b", "late"})
    total = 0
    for key in d.keys() & {"a", "b"}:
        total += d[key]
    print("total", total, len(d.keys() - e.keys()), bool(d.keys() & {"no"}))
    print("chain", sorted((d.keys() | e.keys()) - {"b"} - set(["c"])))


def number_keys() -> None:
    d = {1: "x", 2: "y"}
    print("float", sorted(d.keys() - {1.0}), sorted({1.0, 5.0} - d.keys()), len(d.keys() | {1.0, 2.0}))
    print("float", len(d.keys() & {1.0, 9.0}), len(d.keys() ^ {1.0, 9.0}), d.keys().isdisjoint({2.0}))
    print("same", sorted(d.keys() | [3, 3]), len({1} | {1.0}), len({1} ^ {1.0}), len({1} & {1.0}))


def in_place() -> None:
    d = {"a": 1, "b": 2}
    s = {"b", "c"}
    s |= d.keys()
    print("or", sorted(s))
    s -= d.keys()
    print("sub", sorted(s))
    s ^= d.keys()
    print("xor", sorted(s))
    s &= d.keys()
    print("and", sorted(s), d)
    kept = s
    s |= {"z": 1}.keys()
    print("kept", sorted(kept), sorted(s))
    s |= {"y"}
    s |= set()
    print("sets", sorted(s))
    s &= set()
    print("clear", len(s))
    groups = {"g": {"a", "q"}}
    groups["g"] -= d.keys()
    print("item", groups)
    store = Store()
    store.cut(d)
    print("field", sorted(store.names))
    print(store.pair[0], store.pair[1] + 1, store.item.upper(), store.apart, store.view_apart)
    print(sorted(store.more))


def disjoint() -> None:
    d = {"a": 1, "b": 2}
    print("view", d.keys().isdisjoint({"a"}), d.keys().isdisjoint({"z"}), d.keys().isdisjoint(set()))
    print("any", d.keys().isdisjoint(["b"]), d.keys().isdisjoint({"q": 1}), d.keys().isdisjoint(letters()))
    print("any", d.keys().isdisjoint({"b": 1}.keys()), d.keys().isdisjoint("xyz"), d.keys().isdisjoint([1, 2]))
    print("types", {"a"}.isdisjoint({1}), {1}.isdisjoint({1.0}), {1}.isdisjoint([True]), {"a"}.isdisjoint(d.keys()))


def set_methods() -> None:
    d = {"a": 1, "b": 2}
    s = {"a", "c"}
    print("list", sorted(s.union(["a", "x"])), s.intersection(["a", "a"]), s.difference(["a"]))
    print("list", sorted(s.symmetric_difference(["a", "x", "x"])), s.issubset(["a", "c"]), s.issuperset(["a"]))
    print("view", sorted(s.union(d.keys())), s.intersection(d.keys()), s.difference(d.keys()))
    print("view", sorted(s.symmetric_difference(d.keys())), s.issubset(d.keys()), s.issuperset(d.keys()))
    print("empty", sorted(s.union(set())), s.intersection([]), sorted(s.difference([])))
    print("types", len(s.union([1, 2])), sorted(s.difference({1})), s.intersection([1]), s.issubset([1]))
    s.update(d.keys())
    s.difference_update(["c"])
    print("update", sorted(s))
    s.intersection_update(d.keys())
    s.symmetric_difference_update(["a", "k", "k"])
    print("update", sorted(s))


def views() -> None:
    d = {"b": 1, "a": 2}
    pair = ("b", 1)
    print("in", ("b", 1) in d.items(), ("b", 2) in d.items(), ("z", 1) in d.items(), pair in d.items())
    print("in", ("a", 2) not in d.items(), ("a", 2.0) in d.items(), (1, 1) in {1: 1}.items())
    print("in", ("k", "v") in {"k": "v"}.items(), 1 in d.values(), "b" in d.keys())
    print("sorted", sorted(d.keys()), sorted(d.values()), sorted(d.keys(), reverse=True))
    print("key", sorted(d.keys(), key=lambda k: d[k]))
    print("join", ",".join(d.keys()), "-".join({"k": "v", "l": "w"}.values()), "+".join({"s"}), "/".join(d))
    count = 0
    for item in {1} | {"a"}:
        count += 1 if item == 1 or item == "a" else 5
    print("both", count, len({1, 2} ^ {"a", "b"}), sorted({1, 2} - {"a"}), {1} & {"a"})


def untyped_parts(a: object, b: object) -> None:
    print("sub", sorted(set(a - b)), "and", sorted(set(a & b)), "xor", sorted(set(a ^ b)), "or", sorted(set(a | b)))


def failed(a: object, b: object) -> str:
    try:
        return str(a - b)
    except TypeError:
        return "TypeError"


def untyped() -> None:
    d = {1: 1, 2: 2}
    untyped_parts(boxed({1, 2, 3}), boxed({3, 4}))
    untyped_parts(boxed(d.keys()), boxed({2.0, 5.0}))
    untyped_parts(boxed({2, 5}), boxed(d.keys()))
    untyped_parts(boxed(d.keys()), boxed([2, 7]))
    a = boxed(12)
    b = boxed(10)
    print("bits", a & b, a ^ b, a | b, a & 4, 3 ^ a, boxed(True) & boxed(False), boxed(True) ^ boxed(1))
    print("fail", failed(boxed({1}), boxed([1])), failed(boxed({1}), boxed(1)), failed(boxed("a"), boxed({1})))
    s = boxed({7})
    print("pop", s.pop(), s.isdisjoint([7]), boxed({7}).isdisjoint([7]), boxed(d.keys()).isdisjoint({1}))
    xs = boxed([1, 2, 3])
    print("pop", xs.pop(), xs.pop(0), xs)
    m = boxed({"a": 1, "b": 2})
    print("pop", m.pop("a"), m.pop("z", 5), m)
    key, value = m.popitem()
    print("popitem", key, value, m)
    for thing in (boxed({"a": 1}), boxed({1})):
        try:
            print(thing.pop("a"))
        except TypeError:
            print("TypeError")
    try:
        s.pop()
    except KeyError as e:
        print("empty", e)
    items = boxed({"a": 1}.items())
    print("entry", len(list(items)), boxed(("a", 1)) in items)


def old_forms() -> None:
    d = {"a": 1, "b": 2}
    print("dict", d.pop("a"), d.pop("a", 7), d)
    items = [1, 2, 3]
    print("list", items.pop(), items.pop(0), items)


def main(args: list[str]) -> None:
    pop_pairs()
    pop_items()
    key_operators()
    number_keys()
    in_place()
    disjoint()
    set_methods()
    views()
    untyped()
    old_forms()
