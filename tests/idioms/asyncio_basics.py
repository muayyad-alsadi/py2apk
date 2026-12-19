import asyncio
async def work(name: str, delay: float) -> str:
    await asyncio.sleep(delay)
    return name.upper()
async def count(n: int) -> int:
    await asyncio.sleep(0)
    return n * 2
async def note(x: int) -> None:
    await asyncio.sleep(0.01)
async def run_all() -> int:
    a, b = await asyncio.gather(work("x", 0.05), count(4))
    print(a, b + 1)
    names = await asyncio.gather(*[work(n, 0.01) for n in ["p", "q"]])
    print(names)
    await asyncio.gather(note(1), note(2))
    await asyncio.gather(*(note(i) for i in range(3)))
    task = asyncio.create_task(count(21))
    tasks = [asyncio.create_task(count(i)) for i in range(3)]
    for t in tasks:
        print(await t)
    total = 0
    for t in tasks:
        total += await t
    print(total)
    return await task
def main(args: list[str]) -> None:
    result = asyncio.run(run_all())
    print(result)
