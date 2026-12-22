from collections.abc import Iterator
from contextlib import contextmanager, suppress


@contextmanager
def tag_scope(label: str) -> Iterator[str]:
    print("enter", label)
    try:
        yield label
    finally:
        print("exit", label)


def parse_lines(lines: list[str]) -> Iterator[int]:
    for line in lines:
        try:
            yield int(line)
        except ValueError:
            print("skip", line)


def last_yield_in_try(flag: int) -> Iterator[int]:
    try:
        if flag == 1:
            raise ValueError("boom")
        yield 10
    except ValueError:
        print("caught_last")


def try_finally_with_param(tag: str) -> Iterator[int]:
    try:
        yield 1
        yield 2
    finally:
        print("finally", tag)


def with_ctx_with_param(tag: str) -> Iterator[int]:
    with tag_scope(tag) as name:
        yield 1
        print("mid", name)
        yield 2


def suppress_with_param(flag: int) -> Iterator[int]:
    with suppress(ValueError):
        yield flag
        if flag > 0:
            raise ValueError("ignored")
        yield flag + 1
    yield 99


def raise_before_and_after_yield(mode: int) -> Iterator[int]:
    try:
        if mode == 0:
            raise ValueError("before")
        yield 1
        if mode == 1:
            raise ValueError("after")
        yield 2
    except ValueError:
        print("caught_mode", mode)


def back_to_back_and_after() -> Iterator[int]:
    try:
        yield 1
        yield 2
    except ValueError:
        print("never")
    yield 3


def yield_after_plain_try(flag: int) -> Iterator[int]:
    v = 0
    try:
        if flag == 1:
            raise ValueError("plain")
        v = 7
    except ValueError:
        v = 8
    yield v


def try_in_loop_yield_outside(lines: list[str]) -> Iterator[int]:
    total = 0
    for line in lines:
        try:
            total += int(line)
        except ValueError:
            print("bad", line)
    yield total


def yield_in_except_and_after(flag: int) -> Iterator[int]:
    try:
        if flag == 1:
            raise ValueError("err")
        yield 1
    except ValueError:
        yield 2
        print("in_except_after_yield")
    print("after_try")
    yield 3


def bare_raise_after_yield_anon() -> Iterator[int]:
    try:
        raise ValueError("anon")
    except:
        yield 5
        raise


def bare_raise_after_yield_named() -> Iterator[int]:
    try:
        raise ValueError("named")
    except ValueError as e:
        print("named_seen", e is not None)
        yield 6
        raise


def multi_except_tuple(mode: int) -> Iterator[int]:
    try:
        if mode == 0:
            raise ValueError("v")
        raise TypeError("t")
    except (ValueError, TypeError) as e:
        print("tuple_seen", e is not None)
        yield mode + 10
    yield 20


def try_except_finally_combined(fail: int) -> Iterator[int]:
    try:
        yield 1
        if fail == 1:
            raise ValueError("combined")
        yield 2
    except ValueError:
        yield 3
    finally:
        print("combined_finally", fail)


def reused_handler_name(mode: int) -> Iterator[int]:
    try:
        if mode == 0:
            raise ValueError("v")
        raise KeyError()
    except ValueError as e:
        print("reused_val", e is not None)
        yield 1
    except KeyError as e:
        print("reused_key", e is not None)
        yield 2
    yield 3


def shadow_param_e(e: int) -> Iterator[int]:
    yield e
    try:
        raise ValueError("shadow")
    except ValueError as e:
        print("shadow_param_exc", e is not None)
        yield 99


def while_assigned_after_yield() -> Iterator[int]:
    i = 0
    x = 0
    while i < 3:
        try:
            yield i
            if i == 0:
                x = 5
        except ValueError:
            pass
        print("loop_x", x)
        i += 1


def shadow_e_in_loop() -> Iterator[int]:
    for i in range(2):
        e = i + 10
        try:
            if i == 0:
                raise ValueError("loop_shadow")
            yield e
        except ValueError as e:
            print("loop_exc", e is not None)
            yield 88


def helper_values() -> Iterator[int]:
    yield 11
    yield 12


def yield_from_in_try(flag: int) -> Iterator[int]:
    try:
        yield from helper_values()
        if flag == 1:
            raise ValueError("after_yf")
    except ValueError:
        print("caught_yf")
    yield 13


def float_match_augassign_in_try(kind: int) -> Iterator[float]:
    acc = 0.5
    try:
        match kind:
            case 1:
                acc += 1.0
            case _:
                acc += 2.0
        yield acc
        acc += 0.5
        yield acc
    except ValueError:
        print("no_float_err")


def exit_after_yield_in_finally(mode: int) -> Iterator[int]:
    for i in range(2):
        try:
            yield i
            if mode == 0:
                break
            if mode == 1 and i == 0:
                continue
            if mode == 2:
                return
        finally:
            print("exit_fin", mode, i)
    with tag_scope("end"):
        yield 9
        if mode == 1:
            return


def failing_once() -> Iterator[int]:
    yield 1
    raise ValueError("stop_now")


# regression guard: try/except around a full loop with nothing after it
def try_around_full_loop(xs: list[int]) -> Iterator[int]:
    try:
        for x in xs:
            yield x
    except ValueError:
        print("never_full")


def main(args: list[str]) -> None:
    for v in parse_lines(["1", "x", "2"]):
        print("parse", v)
    for v in last_yield_in_try(0):
        print("last0", v)
    for v in last_yield_in_try(1):
        print("last1", v)
    for v in try_finally_with_param("tf"):
        print("tf", v)
    for v in with_ctx_with_param("wc"):
        print("wc", v)
    for v in suppress_with_param(1):
        print("sup1", v)
    for v in suppress_with_param(0):
        print("sup0", v)
    for v in raise_before_and_after_yield(0):
        print("r0", v)
    for v in raise_before_and_after_yield(1):
        print("r1", v)
    for v in raise_before_and_after_yield(2):
        print("r2", v)
    for v in back_to_back_and_after():
        print("b2b", v)
    for v in yield_after_plain_try(0):
        print("pt0", v)
    for v in yield_after_plain_try(1):
        print("pt1", v)
    for v in try_in_loop_yield_outside(["3", "bad", "4"]):
        print("tlo", v)
    for v in yield_in_except_and_after(0):
        print("yie0", v)
    for v in yield_in_except_and_after(1):
        print("yie1", v)
    try:
        for v in bare_raise_after_yield_anon():
            print("anon", v)
    except ValueError:
        print("anon_rethrown")
    try:
        for v in bare_raise_after_yield_named():
            print("named", v)
    except ValueError:
        print("named_rethrown")
    for v in multi_except_tuple(0):
        print("met0", v)
    for v in multi_except_tuple(1):
        print("met1", v)
    for v in try_except_finally_combined(0):
        print("tef0", v)
    for v in try_except_finally_combined(1):
        print("tef1", v)
    for v in reused_handler_name(0):
        print("rhn0", v)
    for v in reused_handler_name(1):
        print("rhn1", v)
    for v in shadow_param_e(7):
        print("spe", v)
    for v in while_assigned_after_yield():
        print("way", v)
    for v in shadow_e_in_loop():
        print("sel", v)
    for v in yield_from_in_try(0):
        print("yf0", v)
    for v in yield_from_in_try(1):
        print("yf1", v)
    for f in float_match_augassign_in_try(1):
        print("fma", f)
    for v in exit_after_yield_in_finally(0):
        print("ex0", v)
    for v in exit_after_yield_in_finally(1):
        print("ex1", v)
    for v in exit_after_yield_in_finally(2):
        print("ex2", v)
    it = failing_once()
    try:
        for v in it:
            print("exhaust1", v)
    except ValueError:
        print("exhaust_caught")
    second_count = 0
    for v in it:
        second_count += 1
        print("exhaust2", v)
    print("exhaust2_count", second_count)
    for v in try_around_full_loop([4, 5]):
        print("full", v)
