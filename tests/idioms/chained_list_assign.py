class Holder:
    def __init__(self) -> None:
        self.p: list[int] = []
        self.q: list[int] = []


def make_list(log: list[str]) -> list[int]:
    log.append("make")
    return [1]


def main(args: list[str]) -> None:
    _ = args
    a = b = [1]
    b.append(2)
    print("chain-basic", a, b, a is b)
    a += [3]
    print("chain-iadd", a, b)

    x = y = z = [10]
    z.append(20)
    print("chain-3", x, y, z, x is y, y is z)

    e1 = e2 = []
    e2.append(7)
    print("chain-empty-list", e1, e2, e1 is e2)

    d1 = d2 = {}
    d2["k"] = 5
    print("chain-empty-dict", d1["k"], d2["k"])

    s1 = s2 = set()
    s2.add(9)
    print("chain-empty-set", 9 in s1, len(s1))

    h = Holder()
    h.p = h.q = [1]
    h.q.append(2)
    print("chain-fields", h.p, h.q, h.p is h.q)

    c1 = [1] if True else [2]
    c1.append(3)
    print("cond-grow", c1)

    log: list[str] = []
    m1 = m2 = make_list(log)
    m2.append(99)
    print("single-eval", m1, m2, log)

    n1 = n2 = 3
    print("const-guard", n1, n2)
