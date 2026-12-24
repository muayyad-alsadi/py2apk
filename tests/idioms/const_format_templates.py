import asyncio
from collections.abc import Callable, Iterator

FMT = "x={}"
FMT2: str = "a={a}, b={b}"
PCT = "p=%d"
PAIR = "%d:%d"
NAMED = "%(k)s=%(v)d"
STAR = "%*d"
SPEC = ">6.2f"
WIDTH = "04d"
ORDER = "{1}-{0}"

class Log:
    items: list[str]

    def __init__(self) -> None:
        self.items = []

    def tick(self, tag: str) -> str:
        self.items.append(tag)
        return tag


def unannotated(n: int):
    return FMT.format(n)


class Greeter:
    prefix: str

    def __init__(self, prefix: str) -> None:
        self.prefix = prefix

    def show(self, n: int) -> str:
        return self.prefix + ":" + FMT.format(n)


def gen_fmt() -> Iterator[str]:
    yield FMT.format(9)
    yield PCT % 4


async def async_fmt(v: float) -> str:
    return f"{v:{SPEC}}"


def shadow_param(PCT: int) -> int:
    return PCT % 4


def main(args: list[str]) -> None:
    print(FMT.format(7))
    print(FMT2.format_map({"a": 1, "b": 2}))
    print(PCT % 3)
    print(PAIR % (1, 2))
    print(NAMED % {"k": "hi", "v": 4})
    print(STAR % (5, 9))
    print(format(1.5, SPEC))
    print(f"{1.5:{SPEC}}")
    print(f"{7:{WIDTH}}")
    print(unannotated(5))
    print(Greeter("g").show(8))

    def inner(n: int) -> str:
        return FMT.format(n)

    print(inner(11))
    fn: Callable[[int], str] = lambda n: PCT % n  # noqa: E731
    print(fn(6))
    print(",".join([FMT.format(i) for i in range(3)]))
    for item in gen_fmt():
        print(item)
    print(asyncio.run(async_fmt(2.5)))
    log = Log()
    print(ORDER.format(log.tick("first"), log.tick("second")))
    print(",".join(log.items))
    print(FMT)
    print(shadow_param(9))
    nums = sorted([3, 9], key=lambda PCT: PCT % 4)
    print(nums[0], nums[1])
