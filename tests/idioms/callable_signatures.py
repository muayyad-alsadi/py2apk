"""Callable[..., R], lambda *args/**kwargs, and keyword calls on function values."""

from __future__ import annotations

from collections.abc import Callable


def _sub(a: int, b: int = 2) -> int:
    return a - b


def main(args: list[str]) -> None:
    f_var: Callable[..., int] = lambda *nums: len(nums)
    print("varargs", f_var(), f_var(1, 2, 3))

    f_kw: Callable[..., int] = lambda **kw: len(kw)
    print("kwargs", f_kw(), f_kw(a=1, b=2))

    f_def: Callable[..., int] = lambda x, y=10: x + y
    print("multi_arity", f_def(5), f_def(5, 2), f_def(x=3, y=4))

    fn: Callable[[int, int], int] = _sub
    print("fn_kw", fn(b=3, a=10))
