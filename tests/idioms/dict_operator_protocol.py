"""Alias-safe empty dict merge inference and custom __or__/__ior__ operators."""

from __future__ import annotations


class Bag:
    total: int

    def __init__(self, total: int) -> None:
        self.total = total

    def __or__(self, other: Bag) -> Bag:
        return Bag(self.total + other.total)


class MutBag:
    total: int

    def __init__(self, total: int) -> None:
        self.total = total

    def __or__(self, other: MutBag) -> MutBag:
        return MutBag(self.total + other.total)

    def __ior__(self, other: MutBag) -> MutBag:
        self.total += other.total
        return self


def main(args: list[str]) -> None:
    a = {}
    a |= {"x": 1}
    a |= [("y", 2)]
    print("empty_dict_ior", a["x"], a["y"])

    b1 = Bag(3)
    b2 = Bag(4)
    b3 = b1 | b2
    b1 |= b2
    print("bag_or", b3.total, b1.total)

    m1 = MutBag(5)
    m_alias = m1
    m1 |= MutBag(6)
    print("mutbag_ior", m1.total, m_alias.total)
