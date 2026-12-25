import asyncio


class GrandBase:
    offset: int

    def __init__(self, offset: int) -> None:
        self.offset = offset

    def sync_base(self, x: int) -> int:
        return x + self.offset

    async def compute(self, x: int) -> int:
        return x + self.offset

    async def ping(self) -> None:
        return


class Base(GrandBase):
    def __init__(self, offset: int) -> None:
        super().__init__(offset)

    def sync_plus(self, x: int) -> int:
        return super().sync_base(x) + 10

    async def inherited_only(self, x: int) -> int:
        return x * 2


class Sub(Base):
    def __init__(self, offset: int) -> None:
        super().__init__(offset)

    async def compute(self, x: int) -> int:
        await super().ping()
        base_val: int = await super().compute(x)
        extra: int = await self.inherited_only(base_val)
        return extra + 1


async def step4(n: int) -> int:
    return n + 1


async def step3(n: int) -> int:
    return await step4(n + 2)


async def step2(n: int) -> int:
    return await step3(n + 3)


async def step1(n: int) -> int:
    return await step2(n + 4)


async def with_defaults(a: int, b: int = 10, c: int = 20) -> int:
    return a + b + c


class Log:
    text: str

    def __init__(self) -> None:
        self.text = ""

    def add(self, item: str) -> None:
        if self.text:
            self.text = self.text + "," + item
        else:
            self.text = item


async def fail_deep(log: Log) -> int:
    try:
        raise ValueError("boom")
    finally:
        log.add("f3")


async def fail_mid(log: Log) -> int:
    try:
        return await fail_deep(log)
    finally:
        log.add("f2")


async def fail_top(log: Log) -> int:
    try:
        return await fail_mid(log)
    finally:
        log.add("f1")


async def ret_int() -> int:
    return 7


async def ret_float() -> float:
    return 2.5


async def ret_bool() -> bool:
    return True


async def ret_str() -> str:
    return "ok"


async def ret_list() -> list[int]:
    return [1, 2, 3]


async def ret_none() -> None:
    return


def combine(a: int, b: int) -> int:
    return a * 10 + b


async def deep_chain(n: int) -> int:
    if n <= 0:
        return 0
    return 1 + await deep_chain(n - 1)


async def run_all() -> None:
    print(await step1(5))
    sub = Sub(3)
    print(sub.sync_plus(4))
    print(await sub.compute(5))
    base_ref: GrandBase = sub
    print(await base_ref.compute(5))
    print(await with_defaults(1))
    print(await with_defaults(1, c=30))

    log = Log()
    try:
        await fail_top(log)
    except ValueError as err:
        print(str(err))
    print(log.text)

    print(await ret_int())
    print(await ret_float())
    print(await ret_bool())
    print(await ret_str())
    xs = await ret_list()
    print(len(xs))
    await ret_none()
    print(combine(await ret_int(), await step4(2)))

    total = 0
    for i in range(3):
        try:
            if i == 1:
                await fail_deep(log)
            total = total + await step4(i)
        except ValueError:
            total = total + 100
    print(total)
    print(await deep_chain(200))


def main(args: list[str]) -> None:
    asyncio.run(run_all())
