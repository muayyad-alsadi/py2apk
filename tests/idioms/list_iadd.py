import asyncio
from dataclasses import dataclass

class Counter:
    count: int

    def __init__(self) -> None:
        self.count = 0


class Box:
    items: list[int]

    def __init__(self, vals: list[int]) -> None:
        self.items = vals


class InitBox:
    def __init__(self) -> None:
        self.items: list[int] = [1]


class InferredBox:
    def __init__(self) -> None:
        self.items = [10]


@dataclass
class DataBox:
    items: list[int]


class PropBox:
    _items: list[int]
    sets: int

    def __init__(self) -> None:
        self._items = [1]
        self.sets = 0

    @property
    def items(self) -> list[int]:
        return self._items

    @items.setter
    def items(self, value: list[int]) -> None:
        self.sets += 1
        self._items = value


def get_box(box: Box, ctr: Counter) -> Box:
    ctr.count += 1
    return box


def get_idx(ctr: Counter) -> int:
    ctr.count += 1
    return 0


async def extra() -> list[int]:
    return [8, 9]


async def async_iadd() -> list[int]:
    xs = [1]
    alias = xs
    xs += await extra()
    return alias


def main(args: list[str]) -> None:
    a = [1]
    b = a
    a += [2]
    print("alias1", b)

    b += [3]
    print("alias2", a)

    a += a
    print("self", a)

    a += []
    print("empty", len(a))

    c = [1]
    c += (3, 4)
    c += range(2)
    print("iter", c)

    d: list[int] = []
    d += range(2)
    print("empty_range", d)

    e = [1, 2]
    eb = e
    e *= 2
    print("mul2", eb)
    e *= 1
    print("mul1", eb)
    e *= 0
    print("mul0", eb)
    e2 = [5]
    e2 *= -1
    print("mulneg", e2)

    ctr = Counter()
    bx = Box([1])
    bx_alias = bx.items
    get_box(bx, ctr).items += [2]
    print("field", bx_alias, ctr.count)

    ib = InitBox()
    ib.items += [2]
    print("initbox", ib.items)

    inf = InferredBox()
    inf_alias = inf.items
    inf_alias.append(20)
    print("inferred", inf.items)

    db = DataBox([4])
    db.items += [5]
    print("dc", db.items)

    pb = PropBox()
    pb.items += [2]
    print("prop", pb.items, pb.sets)

    rows = [[1], [2]]
    rows[get_idx(ctr)] += [9]
    print("sub", rows[0], ctr.count)

    nl = [1]
    nl_alias = nl
    ns = {1}
    ns_alias = ns

    def mutate() -> None:
        nonlocal nl, ns
        nl += [2]
        ns |= {2}

    mutate()
    print("nonlocal", nl_alias, 2 in ns_alias)

    t1 = (1, 2)
    t2 = t1
    t1 += (3,)
    print("tuple", len(t1), len(t2))

    bs = b"a"
    bs2 = bs
    bs += b"b"
    print("bytes", len(bs), len(bs2))

    s1 = "hi"
    s2 = s1
    s1 += "!"
    print("str", s1, s2)

    n1 = 3
    n2 = n1
    n1 += 4
    print("int", n1, n2)

    p1 = [1]
    p2 = p1
    p1 = p1 + [2]
    print("add", p1, p2)

    print("async", asyncio.run(async_iadd()))
