"""Names that the program owns: they hide globals and builtins."""

from __future__ import annotations

n = 5


def bump() -> None:
    global n
    n += 1


def comprehension_does_not_hide_the_global(x: int) -> int:
    xs = [n for n in [x, 1]]
    return n + len(xs)


def sorted(a: str) -> str:
    return f"sorted {a}"


def list(a: str) -> str:
    return f"list {a}"


def int(a: str) -> str:
    return f"int {a}"


def reversed(a: str) -> str:
    return f"reversed {a}"


def enumerate(a: str) -> str:
    return f"enumerate {a}"


def divmod(a: str) -> str:
    return f"divmod {a}"


def main(args: list[str]) -> None:
    bump()
    print(comprehension_does_not_hide_the_global(3))
    first = sorted("a")
    second = list("b")
    third = int("c")
    fourth = reversed("d")
    fifth = enumerate("e")
    sixth = divmod("f")
    print(first + "!", second + "!", third + "!")
    print(fourth + "!", fifth + "!", sixth + "!")
