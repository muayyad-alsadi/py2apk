import asyncio


def add(a: int, b: int) -> int:
    return a + b


class Box:
    def __init__(self, n: int) -> None:
        self.n = n

    def total(self, k: int) -> int:
        return self.n * k

    async def go(self) -> int:
        return await asyncio.to_thread(self.total, 7)


async def three() -> int:
    await asyncio.sleep(0)
    return 3


def arg() -> int:
    print("arg")
    return 5


def show(value: int) -> int:
    print("work", value)
    return value


async def go() -> None:
    first = asyncio.create_task(asyncio.to_thread(show, arg()))
    print(await first)
    jobs: list[asyncio.Task[int]] = []
    for i in range(4):
        jobs.append(asyncio.create_task(asyncio.to_thread(add, i, i * 10)))
    for i in range(3):
        j = i * 2
        jobs.append(asyncio.create_task(asyncio.to_thread(add, i, j)))
    for t in jobs:
        print(await t)
    print(await asyncio.to_thread(add, b=2, a=1))
    b = Box(5)
    c = asyncio.to_thread(b.total, 2)
    b = Box(100)
    print(await c, b.n)
    print(await b.go())
    x = 4
    print(await asyncio.to_thread(add, await three(), x))


def main(args: list[str]) -> None:
    asyncio.run(go())


if __name__ == "__main__":
    main([])
