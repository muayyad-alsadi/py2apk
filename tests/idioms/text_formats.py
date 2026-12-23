import asyncio
from collections.abc import Callable, Iterator
from dataclasses import dataclass


@dataclass
class Box:
    x: int
    label: str


def step(tag: str) -> str:
    print(f"eval:{tag}")
    return tag


def step_int(tag: str, val: int) -> int:
    print(f"eval:{tag}")
    return val


def get_map() -> dict[str, str]:
    print("eval:map")
    return {"a": "alpha", "b": "beta", "a-b": "dash"}


def fmt_unannotated_method(n: int):
    return "{0:04d}".format(n)


def fmt_unannotated_builtin(x: float):
    return format(x, ".2f")


def local_shadow_format() -> str:
    def format(v: int) -> str:
        return f"shadow:{v}"

    return format(9)


def gen_hold() -> Iterator[str]:
    yield "{1}-{0}".format(step("g1"), step("g2"))


async def async_hold() -> str:
    return "{1}-{0}".format(step("a1"), step("a2"))


def main(args: list[str]) -> None:
    box = Box(42, "ok")
    nums = [10, 20, 30]
    info: dict[str, str] = {"key": "val"}

    # str.format: positional, auto, named, escapes, conversions, paths, nested specs
    print("{0:04d} {1}".format(7, "a"))
    print("{} + {} = {}".format(1, 2, 3))
    print("{name}: {val:.2f}".format(name="pi", val=3.14159))
    print("{{ {0} }}".format("x"))
    print("{0!s} {0!r} {1!a}".format("hi", "a\nb"))
    print("{0.x} {0.label} {d[key]} {1[0]}".format(box, nums, d=info))
    print("{0:{1}d}|{x:{w}.{p}f}".format(7, 4, x=3.14159, w=6, p=2))

    # str.format: repeated, out-of-order, unused args (left-to-right eval once)
    print("{0}-{0}".format(step("r")))
    print("{1}-{0}".format(step("first"), step("second")))
    print("{0}".format(step("keep"), step("drop")))

    # unannotated return functions
    print(fmt_unannotated_method(12))
    print(fmt_unannotated_builtin(2.5))

    # format_map and mapping %
    m: dict[str, str] = {"name": "ada", "a-b": "hyphen"}
    print("{name}!".format_map(m))
    print("{a}-{b}".format_map(get_map()))
    mixed: dict[str, object] = {"n": 7, "s": "hi", "f": 2.5}
    print("%(n)04d %(s)s %(f).1f" % mixed)
    print("%(a-b)s=100%%" % m)
    print("%(x)d %(y)s" % {"x": 5, "y": "ok"})
    print("%(a)s-%(b)s" % get_map())

    # format() builtin and shadowed local format
    print(format(7))
    print(format("hi", ""))
    print(format(3.5, ".2f"))
    print(local_shadow_format())

    # %* / %.* / negative width & precision / eval order / %s %r / C length letters
    print("|%*d|%*s|%-*s|" % (4, 7, 5, "hi", 5, "hi"))
    print("|%*i|%-*r|" % (4, 9, 6, "ab"))
    print("|%.*f|%*.*f|" % (2, 3.5, 7, 2, 3.5))
    print("|%*d|%*s|" % (-4, 7, -5, "hi"))
    print("|%.*f|" % (-2, 3.5))
    print("|%*d|" % (step_int("w", 4), step_int("n", 7)))
    opt_none: str | None = None
    opt_some: str | None = "txt"
    print("%s|%r|%r|%r|%r|%r" % (box, nums, opt_none, opt_some, 1.5, box))
    print("%ld %hd %.1Lf" % (12, 3, 4.5))

    # Tuple pre-evaluation hold idiom in lambda, comprehension, generator, async def
    fn: Callable[[str, str], str] = lambda a, b: "{1}:{0}".format(step(a), step(b))
    print(fn("l1", "l2"))
    comp = ["{1}:{0}".format(step(t), step("c")) for t in ["x", "y"]]
    print(comp)
    for item in gen_hold():
        print(item)
    print(asyncio.run(async_hold()))
