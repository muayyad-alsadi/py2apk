import asyncio
async def one() -> int:
    return 1
async def two() -> str:
    return "two"
async def both() -> str:
    a, b = await asyncio.gather(one(), two())
    return f"{a} {b}"
def main(args: list[str]) -> None:
    print(asyncio.run(both()))
