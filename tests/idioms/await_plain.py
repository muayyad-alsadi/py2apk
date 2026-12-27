import asyncio


async def none() -> None:
    print("none")


async def text(a: str, n: int = 2) -> str:
    return a * n


async def half(x: float) -> float:
    return x / 2


async def items(n: int) -> list[int]:
    return [i for i in range(n)]


async def pair(a: int) -> tuple[int, str]:
    return a, "p"


async def maybe(a: int) -> str | None:
    if a > 0:
        return "yes"
    return None


async def bad(a: int) -> int:
    if a == 1:
        raise ValueError("bad")
    return a


async def fact(n: int) -> int:
    if n <= 1:
        return 1
    return n * await fact(n - 1)


async def even(n: int) -> bool:
    if n == 0:
        return True
    return await odd(n - 1)


async def odd(n: int) -> bool:
    if n == 0:
        return False
    return await even(n - 1)


async def chain(n: int) -> int:
    return len(await text("ab", n)) + await bad(5)


class K:
    async def m(self) -> str:
        return await text("k")


async def go() -> None:
    await none()
    print(await text("a"), await text(n=3, a="b"))
    print(await half(5.0))
    print(len(await items(4)))
    a, b = await pair(3)
    print(a, b)
    print(await maybe(1), await maybe(0))
    try:
        print(await bad(1))
    except ValueError as e:
        print("caught", str(e))
    print(await fact(6), await even(7), await chain(3))
    t = asyncio.create_task(text("t"))
    print(await t, await K().m())
    print(await asyncio.gather(text("g"), text("h", 1)))


def main(args: list[str]) -> None:
    asyncio.run(go())


if __name__ == "__main__":
    main([])
