class Bag:
    items: set[int]

    def __init__(self) -> None:
        self.items = {1, 2}


def add_in_place(s: set[int]) -> None:
    s |= {9, 10}


def main(args: list[str]) -> None:
    a = {1, 2, 3}
    b = {2, 3, 4}
    print(sorted(a ^ b))
    print(sorted(a.symmetric_difference(b)))
    print(sorted(a | b))
    print(sorted(a.union(b)))

    alias = a
    a |= {4}
    print(sorted(a), sorted(alias))
    a &= {2, 3, 4}
    print(sorted(a), sorted(alias))
    a -= {3}
    print(sorted(a), sorted(alias))
    a ^= {2, 5}
    print(sorted(a), sorted(alias))

    add_in_place(a)
    print(sorted(a), sorted(alias))

    self_xor = {1, 2}
    self_xor_alias = self_xor
    self_xor ^= self_xor
    print(len(self_xor), len(self_xor_alias))

    bag = Bag()
    bag_alias = bag.items
    bag.items |= {3}
    print(sorted(bag.items), sorted(bag_alias))

    d = {"b": 2, "a": 1, "c": 3}
    print(sorted(d))

    small = {1, 2}
    big = {1, 2, 3}
    other = {4, 5}
    print(small.issubset(big), big.issubset(small))
    print(big.issuperset(small), small.issuperset(big))
    print(small.isdisjoint(other), small.isdisjoint(big))

    m = {1, 2}
    m_alias = m
    m.update({2, 3})
    print(sorted(m), sorted(m_alias))
    m.intersection_update({2, 3, 4})
    print(sorted(m), sorted(m_alias))
    m.difference_update({3})
    print(sorted(m), sorted(m_alias))
    m.symmetric_difference_update({2, 5})
    print(sorted(m), sorted(m_alias))
