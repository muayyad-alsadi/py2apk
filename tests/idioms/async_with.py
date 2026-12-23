import asyncio
from collections.abc import AsyncIterator
from contextlib import nullcontext


class BoolExit:
    label: str

    def __init__(self, label: str) -> None:
        self.label = label

    async def __aenter__(self) -> str:
        print("enter " + self.label)
        return self.label

    async def __aexit__(
        self,
        exc_type: BaseException | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool:
        state = "none" if exc_type is None else "error"
        print("exit " + self.label + " " + state)
        return False


class StopExit:
    label: str

    def __init__(self, label: str) -> None:
        self.label = label

    async def __aenter__(self) -> str:
        print("enter " + self.label)
        return self.label

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool:
        state = "none" if exc_type is None else "error"
        print("stop " + self.label + " " + state)
        return True


class NoneExit:
    label: str

    def __init__(self, label: str) -> None:
        self.label = label

    async def __aenter__(self) -> str:
        print("enter " + self.label)
        return self.label

    async def __aexit__(
        self,
        exc_type: BaseException | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> None:
        state = "none" if exc_type is None else "error"
        print("none " + self.label + " " + state)


class OptionalExit:
    label: str
    choice: int

    def __init__(self, label: str, choice: int) -> None:
        self.label = label
        self.choice = choice

    async def __aenter__(self) -> str:
        print("enter " + self.label)
        return self.label

    async def __aexit__(
        self,
        exc_type: BaseException | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool | None:
        state = "none" if exc_type is None else "error"
        print("optional " + self.label + " " + state)
        if self.choice == 0:
            return None
        if self.choice == 1:
            return False
        return True


class ObjectExit:
    label: str
    allow: bool

    def __init__(self, label: str, allow: bool) -> None:
        self.label = label
        self.allow = allow

    async def __aenter__(self) -> str:
        print("enter " + self.label)
        return self.label

    async def __aexit__(
        self,
        exc_type: BaseException | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> object:
        state = "none" if exc_type is None else "error"
        print("object " + self.label + " " + state)
        return self.allow


class PairExit:
    label: str

    def __init__(self, label: str) -> None:
        self.label = label

    async def __aenter__(self) -> tuple[str, str]:
        print("enter " + self.label)
        return ("x", "y")

    async def __aexit__(
        self,
        exc_type: BaseException | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool:
        state = "none" if exc_type is None else "error"
        print("exit " + self.label + " " + state)
        return False


class RaisingExit:
    async def __aenter__(self) -> str:
        print("enter raise")
        return "r"

    async def __aexit__(
        self,
        exc_type: BaseException | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool:
        print("raising exit")
        raise RuntimeError("exit-fail")


class FailEnter:
    async def __aenter__(self) -> str:
        print("fail enter")
        raise ValueError("enter-fail")

    async def __aexit__(
        self,
        exc_type: BaseException | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool:
        print("fail exit")
        return False


class Holder:
    item: str

    def __init__(self) -> None:
        self.item = ""


class Counter:
    hits: int

    def __init__(self) -> None:
        self.hits = 0


class GateState:
    active: int
    peak: int

    def __init__(self) -> None:
        self.active = 0
        self.peak = 0


async def demo_order() -> None:
    async with BoolExit("a") as first, BoolExit("b") as second:
        print("body", first, second)


async def demo_no_as() -> None:
    async with BoolExit("noas"):
        print("noas body")


async def demo_targets() -> None:
    holder = Holder()
    async with BoolExit("attr") as holder.item:
        print("attr", holder.item)
    values = [""]
    async with BoolExit("sub") as values[0]:
        print("sub", values[0])


async def demo_pairs() -> None:
    async with PairExit("tuple") as (a, b):
        print("tuple", a, b)
    try:
        async with PairExit("bad") as (a, b, c):
            print("never", a, b, c)
    except ValueError:
        print("bad tuple caught")


async def demo_many() -> None:
    async with BoolExit("m1"), BoolExit("m2"), BoolExit("m3"):
        print("many body")


async def demo_nested() -> None:
    async with BoolExit("outer"):
        async with BoolExit("inner"):
            print("nested body")


async def demo_exits() -> None:
    async with NoneExit("none") as value:
        print("none body", value)
    try:
        async with NoneExit("none-err"):
            raise ValueError("none")
    except ValueError:
        print("none caught")
    try:
        async with BoolExit("err"):
            raise ValueError("bool")
    except ValueError:
        print("bool caught")
    async with StopExit("stop"):
        raise ValueError("stop")
    print("stop after")
    async with OptionalExit("opt-normal", 0) as value:
        print("opt normal", value)
    try:
        async with OptionalExit("opt-none", 0):
            raise ValueError("opt")
    except ValueError:
        print("opt none caught")
    try:
        async with OptionalExit("opt-false", 1):
            raise ValueError("opt")
    except ValueError:
        print("opt false caught")
    async with OptionalExit("opt-true", 2):
        raise ValueError("opt")
    print("opt true after")
    try:
        async with ObjectExit("obj-false", False):
            raise ValueError("obj")
    except ValueError:
        print("obj false caught")
    async with ObjectExit("obj-true", True):
        raise ValueError("obj")
    print("obj true after")


async def demo_failures() -> None:
    try:
        async with RaisingExit():
            print("raise body")
    except RuntimeError:
        print("exit failed")
    try:
        async with FailEnter():
            print("never enter")
    except ValueError:
        print("enter failed")


async def int_return() -> int:
    async with BoolExit("retint"):
        return 9


async def demo_returns() -> None:
    result = await int_return()
    print("int return", result)


async def demo_loops() -> None:
    for i in [1, 2, 3]:
        async with BoolExit(f"loop{i}"):
            if i == 1:
                print("loop one")
            elif i == 2:
                continue
            else:
                break
    for i in [1, 2, 3]:
        async with BoolExit("local"):
            if i == 1:
                carried = 5
            print("carried", carried)


async def demo_names() -> None:
    ok = "ok"
    mgr = "mgr"
    e = "e"
    async with BoolExit("names") as value:
        print("names", ok, mgr, e, value)


async def demo_nonlocal() -> None:
    x = ""

    def inner() -> None:
        nonlocal x
        x = x + "!"

    async with BoolExit("nl") as x:
        inner()
        print("nl inside", x)
    inner()
    print("nl after", x)


async def demo_generator() -> AsyncIterator[int]:
    async with BoolExit("gen"):
        yield 1
        yield 2


async def demo_yield() -> None:
    values: list[int] = []
    async for item in demo_generator():
        values.append(item)
    print("yielded", values)


async def bump(lock: asyncio.Lock, counter: Counter) -> None:
    async with lock:
        current = counter.hits
        await asyncio.sleep(0)
        counter.hits = current + 1


async def demo_lock() -> None:
    lock = asyncio.Lock()
    counter = Counter()
    tasks = [asyncio.create_task(bump(lock, counter)) for _ in range(20)]
    for task in tasks:
        await task
    print("lock count", counter.hits, lock.locked())


async def gate_worker(
    sem: asyncio.Semaphore, guard: asyncio.Lock, state: GateState
) -> None:
    async with sem:
        async with guard:
            state.active += 1
            if state.active > state.peak:
                state.peak = state.active
        await asyncio.sleep(0.01)
        async with guard:
            state.active -= 1


async def demo_semaphore() -> None:
    sem = asyncio.Semaphore(2)
    guard = asyncio.Lock()
    state = GateState()
    tasks = [asyncio.create_task(gate_worker(sem, guard, state)) for _ in range(6)]
    for task in tasks:
        await task
    print("sem", state.peak, state.active, sem.locked())


async def demo_protocols() -> None:
    sem = asyncio.Semaphore(0)
    print("sem0", sem.locked())
    sem.release()
    print("sem1", sem.locked(), await sem.acquire(), sem.locked())
    try:
        asyncio.Semaphore(-1)
    except ValueError:
        print("negative")
    bounded = asyncio.BoundedSemaphore(1)
    await bounded.acquire()
    bounded.release()
    try:
        bounded.release()
    except ValueError:
        print("bounded over")
    lock = asyncio.Lock()
    await lock.acquire()
    lock.release()
    try:
        lock.release()
    except RuntimeError:
        print("lock double")
    print("lock state", lock.locked())


async def with_return(lock: asyncio.Lock) -> bool:
    async with lock:
        return True
    return False


async def with_sem_return(sem: asyncio.Semaphore) -> bool:
    async with sem:
        return True
    return False


async def demo_release_paths() -> None:
    lock = asyncio.Lock()
    try:
        async with lock:
            raise ValueError("x")
    except ValueError:
        pass
    print("lock exc", lock.locked())
    print("lock return", await with_return(lock), lock.locked())
    for i in [1]:
        async with lock:
            break
    print("lock break", lock.locked())
    for i in [1, 2]:
        async with lock:
            continue
        break
    print("lock continue", lock.locked())
    sem = asyncio.Semaphore(1)
    try:
        async with sem:
            raise ValueError("x")
    except ValueError:
        pass
    print("sem exc", sem.locked())
    print("sem return", await with_sem_return(sem), sem.locked())
    for i in [1]:
        async with sem:
            break
    print("sem break", sem.locked())
    for i in [1, 2]:
        async with sem:
            continue
        break
    print("sem continue", sem.locked())


async def run_all() -> None:
    await demo_order()
    await demo_no_as()
    await demo_targets()
    await demo_pairs()
    await demo_many()
    await demo_nested()
    await demo_exits()
    await demo_failures()
    await demo_returns()
    await demo_loops()
    await demo_names()
    await demo_nonlocal()
    await demo_yield()
    await demo_lock()
    await demo_semaphore()
    await demo_protocols()
    await demo_release_paths()
    async with nullcontext("nc") as value:
        print("nullcontext", value)


def main(args: list[str]) -> None:
    asyncio.run(run_all())
