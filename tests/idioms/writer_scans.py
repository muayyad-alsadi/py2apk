from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def dummy_cm() -> Iterator[int]:
    yield 1


@contextmanager
def cm_append() -> Iterator[list[int]]:
    xs = [1]
    xs.append(2)
    yield xs


@contextmanager
def cm_empty_list() -> Iterator[list[int]]:
    items = []
    items.append(10)
    items.append(20)
    yield items


@contextmanager
def cm_none_then_str() -> Iterator[str]:
    x = None
    x = "a"
    yield x


def list_in_try() -> list[int]:
    try:
        xs = [1, 2]
        xs.append(3)
        return xs
    except Exception:
        return []


def list_in_with() -> list[int]:
    with dummy_cm() as n:
        xs = [n]
        xs.append(n + 1)
        return xs


def main(args: list[str]) -> None:
    print(list_in_try())
    print(list_in_with())
    with cm_append() as a:
        print(a)
    with cm_empty_list() as b:
        print(b)
    with cm_none_then_str() as c:
        print(c)
