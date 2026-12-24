def mutate_append(xs: list[int]) -> None:
    xs.append(42)


def mutate_index(xs: list[int]) -> None:
    xs[0] = 9


def mutate_iadd(xs: list[int]) -> None:
    xs += [7, 8]


def forward_outer(xs: list[int]) -> None:
    mutate_append(xs)


def same_check(a: list[int], b: list[int]) -> bool:
    a.append(5)
    return a is b


def readonly_sum(xs: list[int]) -> int:
    total = 0
    for v in xs:
        total += v
    return total


class Base:
    def touch(self, xs: list[int]) -> None:
        xs.append(1)


class Sub(Base):
    def touch(self, xs: list[int]) -> None:
        xs.append(2)


class Store:
    def __init__(self, v: list[int]) -> None:
        self.v = v


def ret_same(xs: list[int]) -> list[int]:
    xs.append(100)
    return xs


def main(args: list[str]) -> None:
    _ = args
    a = [1, 2]
    mutate_append(a)
    print("append", a)

    b = [0]
    mutate_index(b)
    print("index", b)

    c = [1]
    mutate_iadd(c)
    print("iadd", c)

    d = [10]
    forward_outer(d)
    print("forward", d)

    e = [1]
    print("same", same_check(e, e), e)

    f = [1, 2, 3]
    print("readonly", readonly_sum(f))

    s: Base = Sub()
    g = [0]
    s.touch(g)
    print("override", g)

    h = [3]
    st = Store(h)
    st.v.append(4)
    print("store", h, st.v)

    r = [5]
    r2 = ret_same(r)
    r2.append(6)
    print("return", r, r2, r is r2)
