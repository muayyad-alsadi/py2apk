"""Module-level mutable globals (int, str, float) with earlier readers."""

from __future__ import annotations

count: int = 0
label: str = "start"
total: float = 1.5


def read_before_writers() -> str:
    return f"{count}:{label}:{total}"


def shadowed(count: int) -> int:
    return count + 100


def bump_one() -> None:
    global count, label
    count += 1
    label = f"{label}-a"


def bump_two(delta: int, add_f: float) -> None:
    global count, total
    count = count + delta
    total += add_f


def nested_bump() -> None:
    def inner() -> None:
        global count
        count += 10

    inner()


def main(args: list[str]) -> None:
    print("init", read_before_writers())
    print("shadow", shadowed(5), read_before_writers())
    bump_one()
    print("after1", read_before_writers())
    bump_two(3, 2.25)
    print("after2", read_before_writers())
    nested_bump()
    print("after3", read_before_writers())
