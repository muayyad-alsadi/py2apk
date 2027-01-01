"""Pass 2 syntax, global, lambda, slice, and format chores."""

from __future__ import annotations

import asyncio as aio
from asyncio import create_task as mk_task
from asyncio import gather as aio_gather
from asyncio import run as aio_run
from asyncio import to_thread as aio_to_thread
from collections.abc import Callable


class Box:
    val: int

    def __init__(self, val: int) -> None:
        self.val = val


class DictHolder:
    d: dict[str, int]

    def __init__(self) -> None:
        self.d = {"a": 1}


# --- Item 2: wider mutable module globals ---
g_flag: bool = False
g_big: long = 10000000000
g_dbl: double = 1.25
g_raw: bytes = b"ab"
g_box: Box = Box(1)
g_opt: int | None = None
g_box_opt: Box | None = None
g_list: list[int] = [1, 2]
g_dict: dict[str, int] = {"x": 1}
g_set: set[int] = {1}


def mutate_globals() -> None:
    global g_flag, g_big, g_dbl, g_raw, g_box, g_opt, g_box_opt
    global g_list, g_dict, g_set
    g_flag = True
    g_big = g_big + 5
    g_dbl = g_dbl + 0.5
    g_raw = b"xyz"
    g_box = Box(42)
    g_opt = 7
    g_box_opt = Box(9)
    g_list.append(3)
    g_dict["y"] = 2
    g_set.add(2)


def clear_opt_globals() -> None:
    global g_opt, g_box_opt
    g_opt = None
    g_box_opt = None


# --- Item 1: from asyncio import & aliased asyncio ---
def _sync_add(a: int, b: int) -> int:
    return a + b


async def _async_three() -> int:
    await aio.sleep(0)
    return 3


async def _run_asyncio_imports() -> str:
    t = mk_task(_async_three())
    v1 = await t
    v2 = await aio_to_thread(_sync_add, await _async_three(), 4)
    pair = await aio_gather(_async_three(), aio.sleep(0))
    return f"{v1}:{v2}:{len(pair)}"


def _shadow_asyncio_name() -> int:
    def to_thread(x: int) -> int:
        return x * 10

    return to_thread(5)


# --- Item 3: lambda and nested def default arguments ---
def test_lambdas() -> None:
    fns: list[Callable[[], int]] = []
    for i in range(3):
        fns.append(lambda i=i: i)
    print("loop_lam", [fn() for fn in fns])

    imm = (lambda x=10: x + 1)()
    print("imm_lam", imm)

    base = 100
    f = lambda x, y=1: x + y
    g = lambda x, y=base: x + y
    base = 999
    print("local_lam", f(5), f(5, 2), g(5), g(5, 2))

    add_k: Callable[[int], int] = lambda x, k=3: x + k
    add_kw: Callable[[int], int] = lambda x, *, k=4: x + k
    print("call_lam", add_k(5), add_kw(5))

    words = ["ccc", "a", "bb"]
    off = 10
    ordered = sorted(words, key=lambda s, o=off: len(s) + o)
    print("key_lam", ",".join(ordered))

    k = 20

    def inner(a: int = 5) -> int:
        return a + k

    fn0: Callable[[], int] = inner
    fn1: Callable[[int], int] = inner
    print("inner_def_val", fn0(), fn1(2))


# --- Item 4: dict |= pairs ---
def test_dict_ior() -> None:
    d: dict[str, int] = {"a": 1}
    alias = d
    d |= [("b", 2), ("a", 10)]
    d |= zip(["c", "d"], [3, 4])
    d |= ((k, v * 2) for k, v in [("e", 5)])
    other = {"f": 6}
    d |= other.items()
    print("dict_ior", alias["a"], alias["b"], alias["c"], alias["e"], alias["f"])

    holder = DictHolder()
    holder.d |= [("k", 9)]
    print("attr_ior", holder.d["a"], holder.d["k"])

    mask = 1
    mask |= 4
    s = {1, 2}
    s |= {3}
    print("other_ior", mask, len(s))


# --- Item 5: stepped slice assign, stepped del, and eval order ---
def _make_rhs(items: list[int], log: list[str]) -> list[int]:
    log.append("rhs")
    items.append(99)
    return [7, 8]


def _bound(val: int, tag: str, log: list[str]) -> int:
    log.append(tag)
    return val


def test_slices() -> None:
    xs = [0, 1, 2, 3, 4, 5]
    xs[::2] = [10, 20, 30]
    print("step_pos", xs)

    xs[::-2] = [100, 200, 300]
    print("step_neg", xs)

    ys = [1, 2, 3, 4]
    ys[::-1] = ys
    print("step_self", ys)

    zs = [1, 2, 3, 4]
    step_one = 1
    zs[1:3:step_one] = [9, 8, 7]
    print("step_one_grow", zs)

    ds = [0, 1, 2, 3, 4, 5]
    del ds[::2]
    print("del_pos", ds)

    ds2 = [0, 1, 2, 3, 4, 5]
    del ds2[::-2]
    print("del_neg", ds2)

    try:
        xs[::2] = [1]
        print("bad_len", "no_err")
    except ValueError:
        print("bad_len", "ValueError")

    try:
        zero = 0
        xs[::zero] = [1]
        print("zero_step", "no_err")
    except ValueError:
        print("zero_step", "ValueError")

    try:
        zero2 = 0
        del xs[::zero2]
        print("zero_del", "no_err")
    except ValueError:
        print("zero_del", "ValueError")

    ev_log: list[str] = []
    ev = [1, 2, 3]
    ev[_bound(1, "lo", ev_log) : _bound(2, "hi", ev_log)] = _make_rhs(ev, ev_log)
    print("eval_order", ev, ",".join(ev_log))


# --- Item 6: inline slice() and sugar.py shadowing ---
def _unannotated_slice_ret(xs: list[int]):
    return xs[slice(1, 4)]


def test_inline_slice_and_shadow() -> None:
    xs = [10, 20, 30, 40, 50]
    print("s1", xs[slice(3)])
    print("s2", xs[slice(1, 4)])
    print("s3", xs[slice(0, 5, 2)])
    print("s_none", xs[slice(None, 2)], xs[slice(3, None)])
    print("s_ret", _unannotated_slice_ret(xs))

    ms = [1, 2, 3, 4, 5]
    ms[slice(0, 5, 2)] = [9, 8, 7]
    del ms[slice(1, 5, 2)]
    print("s_mut", ms)

    def map(a: int, b: int, c: int) -> int:
        return a + b + c

    def filter(a: int | None, b: int) -> int:
        return b + 1 if a is None else b

    print("shadow_sugar", map(1, 2, 3), filter(None, 4))


# --- Item 7: %.*d, known-arity tuple %, "%s" % t fix, and z/n/neg %0*d regressions ---
def _make_pair() -> tuple[int, str]:
    return (7, "ok")


def test_formats() -> None:
    print("prec_pos", "%.*d" % (3, 5), "%.*d" % (0, 0), "%.*d" % (-2, 5))
    print("prec_sign", "%8.*d" % (3, -5), "%+.*d" % (3, 5), "%-8.*d" % (3, 5))
    print("prec_zero", "%08.*d" % (3, 5), "%*.*d" % (-8, 3, 5), "%0*.*d" % (-8, 3, 5))
    print("prec_hex", "%#.*x" % (4, 10), "%#.*o" % (4, 10))

    pair_ii: tuple[int, int] = (4, 9)
    pair_is: tuple[int, str] = (3, "hi")
    one_t: tuple[int] = (42,)
    print("tup_dd", "%d %d" % pair_ii)
    print("tup_ds", "%d %s" % pair_is)
    print("tup_call", "%d %s" % _make_pair())
    print("tup_one_s", "%s" % one_t)

    neg_z = -0.0
    print("z_reg", f"{neg_z:z.1f}", format(neg_z, "z.2f"))
    print("n_reg", f"{1234:n}", format(1234, "n"))
    w = -5
    print("neg_0w", "|%0*d|" % (-5, 3), "|%0*d|" % (w, 3))


def main(args: list[str]) -> None:
    print("asyncio", aio_run(_run_asyncio_imports()), _shadow_asyncio_name())

    mutate_globals()
    print(
        "globals",
        g_flag,
        g_big,
        g_dbl,
        len(g_raw),
        g_box.val,
        g_opt,
        g_box_opt.val if g_box_opt is not None else -1,
        g_list,
        g_dict["y"],
        len(g_set),
    )
    clear_opt_globals()
    print("globals_cleared", g_opt is None, g_box_opt is None)

    test_lambdas()
    test_dict_ior()
    test_slices()
    test_inline_slice_and_shadow()
    test_formats()
