import asyncio
from contextlib import aclosing


async def step(v: int) -> int:
    await asyncio.sleep(0)
    return v


async def add2(a: int, b: int) -> int:
    await asyncio.sleep(0)
    return a + b


async def ret_with_finally(log: list[str]) -> int:
    try:
        await asyncio.sleep(0)
        return 9
    finally:
        await asyncio.sleep(0)
        log.append("fin")


async def agen(log: list[str]) -> int:
    try:
        await asyncio.sleep(0)
        yield 10
        await asyncio.sleep(0)
        yield 20
    finally:
        await asyncio.sleep(0)
        log.append("agen_fin")


async def run() -> None:
    s = await add2(await step(3), await step(4))
    a_and = (await step(0)) and (await step(99))
    a_or = (await step(5)) or (await step(98))
    tern = (await step(11)) if (await step(1)) > 0 else (await step(97))
    chk = (await step(1)) < (await step(2)) < (await step(3))
    lc = [await step(i) for i in range(4) if (await step(i)) > 1]
    print(f"expr:{s},{a_and},{a_or},{tern},{chk},{len(lc)}")

    log: list[str] = []
    rf = await ret_with_finally(log)
    async with aclosing(agen(log)) as g:
        first = await anext(g)
    print(f"fin:{rf},{first},{','.join(log)}")

    ev = asyncio.Event()
    async def trigger(e: asyncio.Event) -> None:
        await asyncio.sleep(0)
        e.set()
    t = asyncio.create_task(trigger(ev))
    await ev.wait()
    await t

    q: asyncio.Queue = asyncio.Queue(2)
    await q.put(10)
    await q.put(20)
    v1 = await q.get()
    q.task_done()
    v2 = await q.get()
    q.task_done()
    await q.join()
    print(f"sync:{ev.is_set()},{v1},{v2},{q.empty()}")


def main(args: list[str]) -> None:
    asyncio.run(run())
