import asyncio
from collections.abc import Callable


async def step(v: int) -> int:
    await asyncio.sleep(0)
    return v


async def note(tag: str, v: int) -> int:
    await asyncio.sleep(0)
    print(tag, v)
    return v


async def items() -> list[int]:
    await asyncio.sleep(0)
    return [1, 2, 3]


async def ok() -> bool:
    await asyncio.sleep(0)
    return True


async def push(xs: list[int]) -> int:
    await asyncio.sleep(0)
    xs.append(9)
    return 1


async def poke(xs: list[int]) -> int:
    await asyncio.sleep(0)
    xs[0] = 50
    return 1


def count(xs: list[str], n: int) -> int:
    return len(xs) + n


def apply(f: Callable[[int], int], v: int) -> int:
    return f(v)


class Base:
    def total(self, a: int, b: int) -> int:
        return a + b


class Box(Base):
    def __init__(self) -> None:
        self.n: int = 0
        self.buf: list[int] = []

    async def bump(self) -> int:
        await asyncio.sleep(0)
        self.n = 100
        return 1

    async def swap(self) -> int:
        await asyncio.sleep(0)
        self.buf = [7, 8]
        return 1

    async def go(self) -> None:
        self.n += await self.bump()
        old = self.buf
        self.buf.append(await self.swap())
        print(self.n, len(old), len(self.buf))
        print(super().total(1, await step(2)))


class Res:
    def __init__(self, name: str) -> None:
        self.name = name

    def __enter__(self) -> "Res":
        print("enter", self.name)
        return self

    def __exit__(self, a: object, b: object, c: object) -> None:
        print("exit", self.name)


async def make(name: str) -> Res:
    await asyncio.sleep(0)
    print("make", name)
    return Res(name)


async def assignments() -> None:
    xs = [1, 2]
    xs[0] += await poke(xs)
    total = 1
    x = 1
    cells = [0, 0]
    ys = [1, 2, 3]

    async def grow() -> int:
        nonlocal total
        await asyncio.sleep(0)
        total = 10
        return 1

    async def index() -> int:
        nonlocal x
        await asyncio.sleep(0)
        x = 7
        return 0

    async def swap() -> int:
        nonlocal ys
        await asyncio.sleep(0)
        ys = [9, 9]
        return 1

    total += await grow()
    cells[await index()] = x
    cut = ys[await swap() :]
    print(xs[0], total, cells[0], len(cut), cut[0])


async def comprehensions() -> None:
    i = 100
    x = 50
    name = "outer"
    xs = [await step(i) for i in range(3)]
    ys = [x * 2 for x in await items()]
    zs = [await step(name) for name in range(2)]
    print(i, x, name, len(xs), len(ys), len(zs))
    pairs = {await note("k", i): await note("v", i * 10) for i in range(2)}
    print(len(pairs), sum(x * 2 for x in await items()))


async def expressions() -> None:
    xs: list[int] = [1]
    print(f"{xs} {await push(xs)}")
    a = (x := await step(1)) + (x := await step(2))
    y = 1
    print(a, x, y < (y := await step(5)) < await step(9))
    print(count([], await step(3)), apply(lambda v: v + 1, await step(3)))
    s = "abc"
    if s and await ok():
        print("yes")
    while xs and await ok():
        xs.pop()
    print(len(xs))
    with Res("a") as first, await make("b") as second:
        print(first.name, second.name)


async def run() -> None:
    await Box().go()
    await assignments()
    await comprehensions()
    await expressions()


def main(args: list[str]) -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main([])
