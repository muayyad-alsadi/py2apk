import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import aclosing, closing

class Guard:
    tag: str

    def __init__(self, tag: str) -> None:
        self.tag = tag

    def __enter__(self) -> str:
        print("enter:" + self.tag)
        return self.tag

    def __exit__(self, exc_type: object, exc_value: object, tb: object) -> bool:
        print("exit:" + self.tag)
        return False


class AsyncGuard:
    tag: str

    def __init__(self, tag: str) -> None:
        self.tag = tag

    async def __aenter__(self) -> str:
        print("aenter:" + self.tag)
        return self.tag

    async def __aexit__(
        self, exc_type: object, exc_value: object, tb: object
    ) -> bool:
        print("aexit:" + self.tag)
        return False


def simple(label: str) -> Iterator[int]:
    try:
        with Guard(label):
            yield 1
            yield 2
            yield 3
    finally:
        print("fin:" + label)


def catch_exc() -> Iterator[int]:
    try:
        yield 1
    except Exception:
        print("caught_exc")
    finally:
        print("fin_exc")


def catch_genexit() -> Iterator[int]:
    try:
        yield 1
    except GeneratorExit:
        print("caught_ge")
        raise


def ignore_genexit() -> Iterator[int]:
    try:
        yield 1
    except GeneratorExit:
        yield 2


def fin_keyerror() -> Iterator[int]:
    try:
        yield 1
    finally:
        print("fin_ke")
        raise KeyError("k")


class Bag:
    def __iter__(self) -> Iterator[int]:
        try:
            with Guard("bag"):
                yield 1
                yield 2
        finally:
            print("fin:bag")


def subgen(tag: str) -> Iterator[int]:
    try:
        yield 10
        yield 20
    finally:
        print("subfin:" + tag)


def outer_yf(inner: Iterator[int]) -> Iterator[int]:
    try:
        yield from inner
    finally:
        print("outerfin")


def close_param(it: Iterator[int]) -> None:
    it.close()


def keyerror_gen() -> Iterator[int]:
    d = {"a": 1}
    yield d["a"]
    yield d["missing"]


def throw_target() -> Iterator[int]:
    try:
        yield 1
    except ValueError:
        print("throw_caught")
        yield 99
    finally:
        print("throw_fin")


def ret_val() -> int:
    print("ret_eval")
    return 77


def early_return() -> int:
    for x in simple("ret"):
        if x == 1:
            return ret_val()
    return 0


async def async_gen(tag: str) -> AsyncIterator[int]:
    try:
        async with AsyncGuard(tag):
            yield 1
            yield 2
            yield 3
    finally:
        print("afin:" + tag)


async def run_async_temp() -> None:
    async for x in async_gen("a_temp"):
        print("at:" + str(x))
        break


async def run_async() -> None:
    ag = async_gen("a_explicit")
    async for x in ag:
        print("ax:" + str(x))
        break
    await ag.aclose()
    await ag.aclose()

    named = async_gen("a_named")
    async for x in named:
        print("an1:" + str(x))
        break
    async for x in named:
        print("an2:" + str(x))

    async with aclosing(async_gen("a_ctx")) as ag2:
        async for x in ag2:
            print("ac:" + str(x))
            break


def main(args: list[str]) -> None:
    g0 = simple("never_started")
    g0.close()
    g0.close()

    g1 = simple("paused")
    for x in g1:
        print("g1:" + str(x))
        break
    g1.close()
    g1.close()
    for x in g1:
        print("unreachable")

    g2 = catch_exc()
    for _ in g2:
        break
    g2.close()

    g3 = catch_genexit()
    for _ in g3:
        break
    g3.close()

    g4 = ignore_genexit()
    for _ in g4:
        break
    try:
        g4.close()
    except RuntimeError:
        print("ignored_ge")

    g5 = fin_keyerror()
    for _ in g5:
        break
    try:
        g5.close()
    except KeyError:
        print("ke_from_close")
    g5.close()

    for x in simple("temp_break"):
        if x == 1:
            break

    for i, x in enumerate(simple("enum_break")):
        if i == 0:
            break

    bag = Bag()
    for x in bag:
        if x == 1:
            break

    print("rv:" + str(early_return()))

    try:
        for x in simple("body_exc"):
            raise ValueError("boom")
    except ValueError:
        print("outer_caught")

    named = simple("named_resume")
    for x in named:
        print("nr1:" + str(x))
        break
    for x in named:
        print("nr2:" + str(x))

    inner = subgen("yf")
    yf = outer_yf(inner)
    for x in yf:
        print("yf:" + str(x))
        break
    yf.close()

    with closing(simple("closing_ctx")) as gc:
        for x in gc:
            print("gc:" + str(x))
            break

    gp = simple("param")
    for _ in gp:
        break
    close_param(gp)

    try:
        for x in keyerror_gen():
            print("kg:" + str(x))
    except KeyError:
        print("kg_caught")

    gt = throw_target()
    for x in gt:
        print("gt1:" + str(x))
        break
    v = gt.throw(ValueError("v"))
    print("gt2:" + str(v))
    for _ in gt:
        pass

    gt0 = throw_target()
    try:
        gt0.throw(ValueError("fresh"))
    except ValueError:
        print("gt0_caught")

    asyncio.run(run_async())
    asyncio.run(run_async_temp())
