import asyncio
import time
from collections.abc import AsyncIterator


async def taker(sem: asyncio.Semaphore) -> None:
    await sem.acquire()


async def lock_taker(lock: asyncio.Lock) -> None:
    await lock.acquire()


async def getter(queue: asyncio.Queue) -> None:
    await queue.get()


async def ended(task: asyncio.Task[None]) -> bool:
    """Wait for ``task``. Return True when it got its value before the cancel."""
    try:
        await task
    except asyncio.CancelledError:
        return False
    return True


async def permits() -> None:
    sem = asyncio.Semaphore(0)
    lock = asyncio.Lock()
    queue = asyncio.Queue()
    lost = 0
    for _ in range(100):
        t = asyncio.create_task(taker(sem))
        await asyncio.sleep(0)
        sem.release()
        t.cancel()
        if not await ended(t):
            await asyncio.wait_for(sem.acquire(), 5.0)
        await lock.acquire()
        t = asyncio.create_task(lock_taker(lock))
        await asyncio.sleep(0)
        lock.release()
        t.cancel()
        if not await ended(t):
            await asyncio.wait_for(lock.acquire(), 5.0)
        lock.release()
        t = asyncio.create_task(getter(queue))
        await asyncio.sleep(0)
        queue.put_nowait("item")
        t.cancel()
        if not await ended(t):
            queue.get_nowait()
        if not sem.locked() or lock.locked() or not queue.empty():
            lost += 1
    print("lost", lost)


async def inner() -> int:
    try:
        await asyncio.sleep(10.0)
    except asyncio.CancelledError:
        return 5
    return 0


async def outer() -> int:
    return await inner()


async def slow_end() -> None:
    try:
        await asyncio.sleep(10.0)
    finally:
        await asyncio.sleep(0.05)
        print("clean")


async def handled() -> None:
    t = asyncio.create_task(outer())
    await asyncio.sleep(0.05)
    t.cancel()
    print(await t)
    try:
        await asyncio.wait_for(slow_end(), timeout=0.05)
    except TimeoutError:
        print("timeout")
    print(await asyncio.wait_for(inner(), 0.05))


async def swallow_then_timeout() -> None:
    try:
        await asyncio.sleep(10.0)
    except asyncio.CancelledError:
        print("swallow")
    try:
        async with asyncio.timeout(0.05):
            await asyncio.sleep(10.0)
    except TimeoutError:
        print("own timeout")


async def timeouts() -> None:
    async with asyncio.timeout(0.02):
        time.sleep(1)
    await asyncio.sleep(0.01)
    print("no old cancel")
    try:
        async with asyncio.timeout(0):
            await asyncio.sleep(1.0)
    except TimeoutError:
        print("zero")
    t = asyncio.create_task(swallow_then_timeout())
    await asyncio.sleep(0.05)
    t.cancel()
    await t


async def quick() -> None:
    raise ValueError("quick")


async def late() -> None:
    await asyncio.sleep(0.01)
    raise ValueError("late")


async def child(name: str, delay: float) -> None:
    await asyncio.sleep(delay)
    print("ran", name)


async def one_group() -> bool:
    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(quick())
    except ExceptionGroup as group:
        return len(group.exceptions) == 1
    return False


async def parent() -> None:
    async with asyncio.TaskGroup() as tg:
        tg.create_task(child("A", 2.0))
        tg.create_task(child("B", 0.3))


async def groups() -> None:
    good = 0
    for _ in range(500):
        if await one_group():
            good += 1
    print("groups", good)
    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(late())
            await asyncio.sleep(0)
            time.sleep(1)
    except ExceptionGroup as group:
        print("group", len(group.exceptions))
    t = asyncio.create_task(parent())
    await asyncio.sleep(0.05)
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        print("cancelled")


async def ticks() -> AsyncIterator[int]:
    try:
        yield 1
        await asyncio.sleep(10.0)
        yield 2
    except asyncio.CancelledError:
        print("gen cancelled")
        raise
    finally:
        await asyncio.sleep(0.01)
        print("gen finally")


async def nested() -> AsyncIterator[int]:
    async for tick in ticks():
        yield tick * 10


async def use() -> None:
    async for tick in nested():
        print("tick", tick)


async def generators() -> None:
    t = asyncio.create_task(use())
    await asyncio.sleep(0.1)
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        print("cancelled")


async def go() -> None:
    await permits()
    await handled()
    await timeouts()
    await groups()
    await generators()


def main(args: list[str]) -> None:
    asyncio.run(go())


if __name__ == "__main__":
    main([])
