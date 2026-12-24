"""Default values of ``long`` and ``double`` parameters and fields."""

from dataclasses import dataclass


@dataclass
class P:
    a: long = 5000000000
    b: double = 2


def f(x: double = 1.0, y: long = 1, z: long = -5000000000) -> str:
    return f"{x} {y} {z}"


class Q:
    def __init__(self, n: long = 7, d: double = -0.5) -> None:
        self.n = n
        self.d = d


def main(args: list[str]) -> None:
    print(f(), f(2.5), f(y=3), P().a, P(1).a)
    print(Q().n, Q().d, Q(8, 1.5).d)
