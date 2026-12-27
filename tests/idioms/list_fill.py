"""Lists that a statement changes or fills, for each kind of name."""

from __future__ import annotations


class Box:
    def __init__(self) -> None:
        self.extended = []
        self.joined = []
        self.cut = [1, 2, 3]

    def fill(self, more: list[int]) -> None:
        self.extended.extend(more)
        self.joined += more
        del self.cut[0]


def change_parameter(xs: list[int]) -> None:
    del xs[0]
    xs[0:1] = [7, 8]


def set_item(xs: list[int]) -> None:
    xs[0] += 40


def change_captured() -> int:
    xs = [1, 2, 3]

    def cut() -> None:
        del xs[0]

    cut()
    return len(xs) + xs[0]


def main(args: list[str]) -> None:
    box = Box()
    box.fill([4, 5])
    box.fill([6])
    print(box.extended, box.joined, box.cut)
    xs = [1, 2, 3]
    change_parameter(xs)
    set_item(xs)
    print(xs, change_captured())
    ys = [1]
    ys += [2, 3]
    ys[1:] = [9]
    print(ys)
