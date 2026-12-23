"""Nested functions, closures, nonlocal, mutable captures, and boxed lambdas."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator


def direct_and_value(k: int) -> None:
    def scale(a: int) -> int:
        return a * k

    def double(a: int) -> int:
        return a * 2

    print("direct", scale(3), double(4))
    fn_cap = scale
    fn_plain = double
    print("val", fn_cap(5), fn_plain(6))


def make_adder(base: int) -> Callable[[int], int]:
    def add(x: int) -> int:
        return base + x

    return add


def late_binding() -> int:
    def read_x() -> int:
        return x

    x = 42
    return read_x()


def nonlocal_counter() -> None:
    n = 0
    label: str | None = None
    items: list[int] = [1]

    def inc(step: int) -> int:
        nonlocal n, label
        n += step
        label = f"n={n}"
        items.append(n)
        return n

    def peek() -> str:
        return f"{label}:{len(items)}"

    print("inc1", inc(2), peek())
    print("inc2", inc(3), peek())
    print("items", items)


def three_level() -> int:
    total = 1

    def mid(x: int) -> int:
        def leaf(y: int) -> int:
            nonlocal total
            total += x + y
            return total

        return leaf(10)

    return mid(5)


def recursive_and_siblings(k: int, m: int) -> None:
    def fact(n: int) -> int:
        if n <= 1:
            return k
        return n * fact(n - 1)

    def even_sum(n: int) -> int:
        if n <= 0:
            return m
        return n + odd_sum(n - 1)

    def odd_sum(n: int) -> int:
        if n <= 0:
            return k
        return n + even_sum(n - 1)

    print("fact", fact(4), "sib", even_sum(4))


class Multiplier:
    factor: int

    def __init__(self, factor: int) -> None:
        self.factor = factor

    def apply_twice(self, x: int) -> int:
        def step(v: int) -> int:
            return v * self.factor

        return step(step(x))


def nested_gen(limit: int, scale: int) -> list[int]:
    def produce() -> Iterator[int]:
        for i in range(limit):
            yield i * scale

    return list(produce())


async def nested_async(k: int) -> int:
    async def inner(x: int) -> int:
        await asyncio.sleep(0)
        return x + k

    return await inner(7)


def boxed_lambdas(p: int) -> None:
    x = 1
    f1 = lambda: x
    x = 2
    p = p + 10
    f2 = lambda: p
    fns: list[Callable[[], int]] = []
    for i in range(3):
        fns.append(lambda: i)
    g0 = fns[0]
    g2 = fns[2]
    print("lam", f1(), f2(), g0(), g2())


class _BoxCM:
    tag: str

    def __init__(self, tag: str) -> None:
        self.tag = tag

    def __enter__(self) -> _BoxCM:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> bool:
        return False


def boxed_targets() -> None:
    cur = 0

    def get_cur() -> int:
        return cur

    for cur in [10, 20]:
        pass
    print("for-box", get_cur())

    a, cur = (1, 99)
    print("tup-box", a, get_cur())

    cm: _BoxCM = _BoxCM("init")

    def cm_tag() -> str:
        return cm.tag

    with _BoxCM("inside") as cm:
        print("with-box", cm_tag())

    try:
        raise ValueError("boom")
    except ValueError as err:
        def err_msg() -> str:
            return str(err)

        print("exc-box", err_msg())


def main(args: list[str]) -> None:
    direct_and_value(3)
    add5 = make_adder(5)
    print("factory", add5(7))
    print("late", late_binding())
    nonlocal_counter()
    print("three", three_level())
    recursive_and_siblings(2, 1)
    m = Multiplier(3)
    print("method", m.apply_twice(2))
    print("ngen", nested_gen(4, 5))
    print("nasync", asyncio.run(nested_async(3)))
    boxed_lambdas(5)
    boxed_targets()
