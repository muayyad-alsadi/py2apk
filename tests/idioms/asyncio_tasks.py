import asyncio


def sync_mul(a: int, b: int) -> int:
    return a * b


async def slow_work(delay: float, val: int, log: list[str]) -> int:
    try:
        await asyncio.sleep(delay)
        return val
    except asyncio.CancelledError:
        log.append(f"cancelled:{val}")
        raise


async def run() -> None:
    async def ok() -> int:
        await asyncio.sleep(0)
        return 7

    t: asyncio.Task[int] = asyncio.create_task(ok())
    val = await t
    print(f"task:{val},{t.done()},{t.cancelled()},{t.result()},{t.exception() is None}")

    s_log: list[str] = []
    inner = asyncio.create_task(slow_work(0.03, 5, s_log))
    outer = asyncio.shield(inner)
    outer.cancel()
    outer_cancelled = False
    try:
        await outer
    except asyncio.CancelledError:
        outer_cancelled = True
    inner_val = await inner
    print(f"shield:{outer_cancelled},{inner_val},{inner.cancelled()}")

    wf_timed = False
    try:
        await asyncio.wait_for(asyncio.sleep(1.0), 0.02)
    except asyncio.TimeoutError:
        wf_timed = True

    tm_timed = False
    try:
        async with asyncio.timeout(0.02):
            await asyncio.sleep(1.0)
    except asyncio.TimeoutError:
        tm_timed = True
    print(f"timeout:{wf_timed},{tm_timed}")

    tg_log: list[str] = []
    async def fail_fast() -> None:
        await asyncio.sleep(0.01)
        raise ValueError("boom")

    eg_len = 0
    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(slow_work(1.0, 2, tg_log))
            tg.create_task(fail_fast())
    except ExceptionGroup as eg:
        eg_len = len(eg.exceptions)
    print(f"tg:{eg_len},{','.join(tg_log)}")

    prod = await asyncio.to_thread(sync_mul, 6, 7)
    print(f"thread:{prod}")


def main(args: list[str]) -> None:
    asyncio.run(run())
