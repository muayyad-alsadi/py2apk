import asyncio
from collections.abc import Iterator

LIMIT = 10
SECONDS: int = 60 * 60


def base() -> int:
    return 42


B: int = base()


def total(*numbers: int) -> int:
    acc = 0
    for n in numbers:
        acc += n
    return acc


def count_and_first(*numbers: int) -> str:
    if len(numbers) == 0:
        return "0"
    return f"{len(numbers)}:{numbers[0]}"


def kw_show(**options: str) -> str:
    options["extra"] = "yes"
    parts = [f"{k}={v}" for k, v in options.items()]
    return ",".join(parts)


def wrapper(*args: int, **kwargs: str) -> str:
    return f"{total(*args)}|{kw_show(**kwargs)}"


def kwonly_after_default(a: int = 1, *, b: int) -> int:
    return a * 10 + b


def posonly_kw(a: int, /, **kw: int) -> str:
    parts = [f"{k}={v}" for k, v in kw.items()]
    return f"{a}:" + ",".join(parts)


def mixed(first: int, *rest: int, x: int = 0, **kw: int) -> str:
    s = first + total(*rest) + x
    parts = [f"{k}={v}" for k, v in kw.items()]
    return f"{s}:" + ",".join(parts)


def with_defaults(
    a: int = LIMIT,
    b: int = 60 * 60,
    p: tuple[int, int] = (1, 2),
    c: int = base(),
) -> str:
    return f"{a},{b},{p[0]}+{p[1]},{c}"


def step(tag: str) -> str:
    print("step:" + tag)
    return tag


def order_check(a: str, b: str) -> str:
    return a + "/" + b


class Calc:
    base_val: int

    def __init__(self, base_val: int = 5, *, scale: int = 2) -> None:
        self.base_val = base_val * scale

    def add_all(self, *nums: int) -> int:
        return self.base_val + total(*nums)

    @staticmethod
    def join_tags(*tags: str) -> str:
        return "-".join(tags)


async def async_sum(*nums: int, bonus: int = 1) -> int:
    return total(*nums) + bonus


def gen_nums(*nums: int) -> Iterator[int]:
    for n in nums:
        yield n * 2


class StarGate:
    async def __aenter__(self) -> int:
        return 7

    async def __aexit__(self, *args: object) -> bool:
        print("star_aexit")
        return False


async def run_async() -> int:
    s = await async_sum(1, 2, 3, bonus=4)
    async with StarGate() as v:
        s += v
    return s


def main(args: list[str]) -> None:
    print("B", B)
    print("t0", total(), count_and_first())
    print("t3", total(1, 2, 3), count_and_first(9, 8))
    xs = [4, 5]
    ys = [6]
    print("star", total(1, *xs, *ys))
    print("empty_tup", total(*()))

    d = {"k": "v"}
    print("kw", kw_show(a="1", b="2"))
    print("kw_d", kw_show(**d, z="9"), "orig_has_extra", "extra" in d)
    print("wrap", wrapper(2, 3, p="x"))
    print("kwonly", kwonly_after_default(b=5), kwonly_after_default(3, b=5))
    print("posonly", posonly_kw(1, a=2, b=3))
    print("mixed", mixed(1, *xs, *ys, x=2, **{"m": 7}, n=8))
    print("defs", with_defaults())
    print("defs2", with_defaults(1, 2, (3, 4), 5))
    ord_res = order_check(b=step("first"), a=step("second"))
    print("order", ord_res)

    c = Calc(scale=3)
    print("cls", c.add_all(1, 2), Calc.join_tags("a", "b"))
    print("gen", [n for n in gen_nums(2, 3)])

    def nested(x: int = 1, *more: int, mult: int = 2) -> int:
        return (x + total(*more)) * mult

    print("nested", nested(2, 3, 4, mult=3))
    async_res = asyncio.run(run_async())
    print("async", async_res)
