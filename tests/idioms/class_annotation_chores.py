"""Dataclass options, property deleter, asyncio.Queue[T], and gzip options."""

from __future__ import annotations

import asyncio
from asyncio import Queue
from dataclasses import dataclass
import gzip


@dataclass(eq=False, repr=False)
class CustomDc:
    x: int
    y: str

    def __repr__(self) -> str:
        return f"custom({self.x},{self.y})"


@dataclass(init=False)
class ManualInit:
    x: int

    def __init__(self, x: int) -> None:
        self.x = x * 10


class PropBox:
    _val: int

    def __init__(self, val: int) -> None:
        self._val = val

    @property
    def val(self) -> int:
        return self._val

    @val.setter
    def val(self, v: int) -> None:
        self._val = v

    @val.deleter
    def val(self) -> None:
        self._val = -1


async def _use_queue() -> str:
    q1: asyncio.Queue[int] = asyncio.Queue()
    q2: Queue[str] = Queue()
    await q1.put(7)
    await q2.put("ok")
    a = await q1.get()
    b = await q2.get()
    return f"{a}:{b}"


def main(args: list[str]) -> None:
    c1 = CustomDc(1, "a")
    c2 = CustomDc(1, "a")
    print("dc_eq_false", c1 == c2, c1 == c1, repr(c1))

    m = ManualInit(3)
    print("dc_init_false", m.x)

    pb = PropBox(5)
    print("prop_before", pb.val)
    del pb.val
    print("prop_after_del", pb.val)

    print("queue", asyncio.run(_use_queue()))

    raw = ("hello gzip options " * 8).encode("utf-8")
    c_fast = gzip.compress(raw, compresslevel=1, mtime=123456)
    c_best = gzip.compress(raw, 9, mtime=0)
    print("gzip_rt", gzip.decompress(c_fast) == raw, gzip.decompress(c_best) == raw)
    print("gzip_mtime", c_fast[4], c_fast[5], c_fast[6], c_fast[7])
    try:
        _ = gzip.compress(b"x", compresslevel=10)
        print("gzip_bad", "no_err")
    except Exception:
        print("gzip_bad", "error")
