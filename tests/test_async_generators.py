"""Tests for async generators, async for, and anext."""

from __future__ import annotations

import unittest

from _compile_helpers import (
    _assert_checkcast_before_unbox,
    _assert_positive_compile_cases,
    _assert_rejected_compile_cases,
    _compiled_host_output,
    _compiled_with_stdlib_outputs,
    _run_jvm_case,
)

_POSITIVE_CASES = {
    "module_generator": """\
from collections.abc import AsyncIterator

async def numbers() -> AsyncIterator[int]:
    yield 1
    yield 2
""",
    "element_return": """\
async def letters() -> str:
    yield "a"
    yield "b"
""",
    "iterable_return": """\
from collections.abc import AsyncIterable

async def numbers() -> AsyncIterable[int]:
    yield 1
""",
    "method_generator": """\
from collections.abc import AsyncIterator

class Host:
    base: int

    def __init__(self, base: int) -> None:
        self.base = base

    async def items(self) -> AsyncIterator[int]:
        self.base = self.base + 1
        yield self.base
""",
    "annotations_and_anext": """\
from collections.abc import AsyncIterator, AsyncIterable
from py2apk import Promise

async def make() -> AsyncIterator[int]:
    yield 1

async def consume(source: AsyncIterator[int]) -> int:
    total = 0
    async for item in source:
        total = total + item
    return total

async def consume_any(source: AsyncIterable[int]) -> int:
    total = 0
    async for item in source:
        total = total + item
    return total

async def use() -> int:
    gen = make()
    pending: Promise[int] = anext(gen)
    return await pending
""",
    "async_for_control_and_tuples": """\
async def pairs() -> list[int]:
    yield [1, 2]
    yield [3, 4]

async def run() -> int:
    total = 0
    async for first, second in pairs():
        if first == 3:
            continue
        total = total + first + second
    else:
        total = total + 10
    return total
""",
    "user_async_iterator": """\
from collections.abc import AsyncIterator

class Counter:
    value: int

    def __init__(self, value: int) -> None:
        self.value = value

    def __aiter__(self) -> Counter:
        return self

    async def __anext__(self) -> int:
        value = self.value
        self.value = value - 1
        return value
""",
    "awaited_promise_in_generator": """\
from collections.abc import AsyncIterator
from py2apk import Promise

async def timed(gate: Promise[None]) -> AsyncIterator[int]:
    await gate
    yield 7
""",
    "loop_and_await_in_generator": """\
from collections.abc import AsyncIterator
from py2apk import Promise

async def numbers(gate: Promise[None]) -> AsyncIterator[int]:
    for item in [1, 2]:
        await gate
        yield item
""",
    "user_iterator_interface_return": """\
from collections.abc import AsyncIterator

class Counter:
    done: bool

    def __init__(self) -> None:
        self.done = False

    def __aiter__(self) -> AsyncIterator[int]:
        return self

    async def __anext__(self) -> int:
        return 1
""",
    "local_async_annotations": """\
from collections.abc import AsyncIterator, AsyncIterable

async def make() -> AsyncIterator[int]:
    yield 1

async def local_use() -> int:
    source: AsyncIterator[int] = make()
    total = 0
    async for item in source:
        total = total + item
    return total
""",
}

_REJECTED_CASES = {
    "async_for_sync": (
        "def f() -> None:\n    async for item in items:\n        pass\n",
        "async for is only supported inside async def",
    ),
    "async_for_array": (
        "async def f() -> None:\n"
        "    values = [1, 2]\n"
        "    async for item in values:\n"
        "        pass\n",
        "expected an async iterator or async iterable",
    ),
    "async_for_list_param": (
        "async def f(items: list[int]) -> None:\n"
        "    async for item in items:\n"
        "        pass\n",
        "expected an async iterator or async iterable",
    ),
    "async_for_string": (
        'async def f() -> None:\n    async for item in "abc":\n        pass\n',
        "expected an async iterator or async iterable",
    ),
    "async_for_sync_generator": (
        "def nums() -> int:\n    yield 1\n\n"
        "async def f() -> None:\n"
        "    async for item in nums():\n"
        "        pass\n",
        "expected an async iterator or async iterable",
    ),
    "async_for_missing_methods": (
        "class Bad:\n    value: int\n\n"
        "async def f(source: Bad) -> None:\n"
        "    async for item in source:\n"
        "        pass\n",
        "expected an async iterator or async iterable",
    ),
    "async_for_missing_aiter": (
        "class Bad:\n    value: int\n\n"
        "    async def __anext__(self) -> int:\n"
        "        return 1\n\n"
        "async def f(source: Bad) -> None:\n"
        "    async for item in source:\n"
        "        pass\n",
        "expected an async iterator or async iterable",
    ),
    "async_for_missing_anext": (
        "from collections.abc import AsyncIterator\n\n"
        "class Bad:\n"
        "    def __aiter__(self) -> AsyncIterator[int]:\n"
        "        return self\n\n"
        "async def f(source: Bad) -> None:\n"
        "    async for item in source:\n"
        "        pass\n",
        "expected an async iterator or async iterable",
    ),
    "raw_async_iterator": (
        "from collections.abc import AsyncIterator\n\n"
        "async def f(source: AsyncIterator) -> None:\n"
        "    pass\n",
        "require a type argument",
    ),
    "raw_async_iterable": (
        "from collections.abc import AsyncIterable\n\n"
        "async def f() -> AsyncIterable:\n"
        "    return\n",
        "require a type argument",
    ),
    "malformed_async_iterator": (
        "from collections.abc import AsyncIterator\n\n"
        "async def f(source: AsyncIterator[int, str]) -> None:\n"
        "    pass\n",
        "accept one type argument",
    ),
    "malformed_async_iterable": (
        "from collections.abc import AsyncIterable\n\n"
        "async def f() -> AsyncIterable[int, str]:\n"
        "    return\n",
        "accept one type argument",
    ),
    "unknown_async_element": (
        "from collections.abc import AsyncIterator\n\n"
        "async def f(source: AsyncIterator[Missing]) -> None:\n"
        "    pass\n",
        "unknown type 'Missing'",
    ),
    "anext_default": (
        "async def f(value: int) -> None:\n"
        "    pending = anext(value, 1)\n",
        "anext() default values are unsupported",
    ),
    "anext_keyword": (
        "async def f(value: int) -> None:\n"
        "    pending = anext(value, default=1)\n",
        "anext() does not accept keyword arguments",
    ),
    "anext_outside_async": (
        "from py2apk import Promise\n\n"
        "def f(value: Promise[int]) -> None:\n"
        "    pending = anext(value)\n",
        "anext() is only supported inside async def",
    ),
    "anext_non_async": (
        "async def f(value: int) -> None:\n"
        "    pending = anext(value)\n",
        "expected an async iterator or async iterable",
    ),
    "yield_wrong_type": (
        "from collections.abc import AsyncIterator\n\n"
        "async def f() -> AsyncIterator[int]:\n"
        '    yield "bad"\n',
        "yield type",
    ),
    "yield_none_return": (
        "async def f() -> None:\n    yield 1\n",
        "async generator requires an element type",
    ),
    "async_yield_from": (
        "async def f() -> int:\n    yield from g()\n",
        "yield from is unsupported",
    ),
    "return_value": (
        "async def f() -> int:\n    yield 1\n    return 2\n",
        "a generator return cannot carry a value",
    ),
    "async_with": (
        "async def f() -> None:\n"
        "    async with resource():\n"
        "        pass\n",
        "unsupported statement AsyncWith",
    ),
    "asynccontextmanager": (
        "from contextlib import asynccontextmanager\n\n"
        "@asynccontextmanager\n"
        "async def f() -> int:\n    yield 1\n",
        "async def is unsupported",
    ),
    "aclosing": (
        "from contextlib import aclosing\n\n"
        "async def f() -> None:\n"
        "    async with aclosing(source()) as item:\n"
        "        pass\n",
        "unsupported statement AsyncWith",
    ),
}

_MAIN_SOURCE = """\
from collections.abc import AsyncIterator, AsyncIterable
from py2apk import Promise
from java.lang import IllegalStateException
from java.util import NoSuchElementException


class Counter:
    base: int

    def __init__(self, base: int) -> None:
        self.base = base

    async def ticks(self, gate: Promise[None]) -> AsyncIterator[int]:
        await gate
        self.base = self.base + 1
        yield self.base
        self.base = self.base + 1
        yield self.base


class UserIter:
    current: int

    def __init__(self, current: int) -> None:
        self.current = current

    def __aiter__(self) -> UserIter:
        return self

    async def __anext__(self) -> int:
        if self.current <= 0:
            raise NoSuchElementException()
        value = self.current
        self.current = value - 1
        return value


async def numbers() -> AsyncIterator[int]:
    yield 1
    yield 2
    yield 3


async def pairs() -> list[int]:
    yield [10, 20]
    yield [30, 40]


async def direct() -> int:
    return await anext(numbers())


async def manual_anext() -> int:
    gen = numbers()
    first_pending: Promise[int] = anext(gen)
    first = await first_pending
    second = await anext(gen)
    third = await anext(gen)
    try:
        await anext(gen)
        print("missed")
    except NoSuchElementException:
        print("stop")
    return first + second + third


async def consume_all() -> int:
    total = 0
    async for item in numbers():
        total = total + item
    return total


async def consume_else() -> int:
    total = 0
    async for item in numbers():
        total = total + item
    else:
        total = total + 100
    return total


async def consume_break() -> int:
    total = 0
    async for item in numbers():
        if item == 2:
            break
        total = total + item
    else:
        total = total + 100
    return total


async def consume_continue() -> int:
    total = 0
    async for item in numbers():
        if item == 2:
            continue
        total = total + item
    return total


async def consume_pairs() -> int:
    total = 0
    async for first, second in pairs():
        total = total + first + second
    return total


async def consume_iterator(source: AsyncIterator[int]) -> int:
    total = 0
    async for item in source:
        total = total + item
    return total


async def consume_local() -> int:
    source: AsyncIterator[int] = numbers()
    total = 0
    async for item in source:
        total = total + item
    return total


async def consume_iterable(source: AsyncIterable[int]) -> int:
    total = 0
    async for item in source:
        total = total + item
    return total


async def concurrent() -> int:
    gate = Promise()
    counter = Counter(10)
    gen = counter.ticks(gate)
    first = anext(gen)
    second = anext(gen)
    busy = 0
    try:
        second.get()
        busy = -1
    except IllegalStateException:
        busy = 5
    gate.complete(None)
    value = await first
    again = await anext(gen)
    print(counter.base)
    print(value)
    print(again)
    return busy


def sync_count() -> int:
    yield 1
    yield 2


def sync_total() -> int:
    total = 0
    for value in sync_count():
        total = total + value
    return total


def main(args: list[str]) -> None:
    print(direct().get())
    print(manual_anext().get())
    print(consume_all().get())
    print(consume_else().get())
    print(consume_break().get())
    print(consume_continue().get())
    print(consume_pairs().get())
    print(consume_iterator(numbers()).get())
    print(consume_local().get())
    print(consume_iterable(UserIter(3)).get())
    print(concurrent().get())
    print(sync_total())
    print(sync_count().next())
"""


_USER_ITERATOR_SOURCE = """\
from collections.abc import AsyncIterator

class Host:
    value: int

    def __init__(self) -> None:
        self.value = 0

    def __aiter__(self) -> Host:
        return self

    async def __anext__(self) -> int:
        self.value = self.value + 1
        return self.value
"""

_SYNC_GENERATOR_SOURCE = """\
def gen() -> int:
    yield 1
    yield 2

def total() -> int:
    out = 0
    for item in gen():
        out = out + item
    return out
"""


class AsyncGeneratorCompileTests(unittest.TestCase):
    def test_positive_compile_table(self) -> None:
        _assert_positive_compile_cases(self, _POSITIVE_CASES)

    def test_rejection_table(self) -> None:
        _assert_rejected_compile_cases(self, _REJECTED_CASES)

    def test_lowers_async_generator_and_concurrency_guard(self) -> None:
        source = """\
from collections.abc import AsyncIterator
from py2apk import Promise

class Host:
    base: int

    def __init__(self, base: int) -> None:
        self.base = base

    async def items(self, gate: Promise[int]) -> AsyncIterator[int]:
        await gate
        self.base = self.base + 1
        yield self.base
        yield 2
"""
        outputs = _compiled_with_stdlib_outputs(source, promise=True)
        host = outputs["Host.j"]
        generator = next(
            text
            for text in outputs.values()
            if ".class public Host$agen$1" in text
        )
        self.assertIn(
            ".method public items(Lpy2apk/Promise;)LHost$agen$1;", host
        )
        self.assertIn("new Host$agen$1", host)
        self.assertIn(
            "invokespecial Host$agen$1/<init>(LHost;Lpy2apk/Promise;)V", host
        )
        for needle in (
            ".implements py2apk/AsyncIterator",
            ".implements py2apk/AsyncIterable",
            ".implements java/lang/Runnable",
            '.field private "$state" I',
            '.field private "$running" Ljava/util/concurrent/atomic/AtomicBoolean;',
            '.field private "$promise" Lpy2apk/Promise;',
            '.field private "self" LHost;',
            '.field private "gate" Lpy2apk/Promise;',
            ".method public __aiter__()Lpy2apk/AsyncIterator;",
            ".method public __anext__()Lpy2apk/Promise;",
            ".method private $step()Ljava/lang/Object;",
            ".method public run()V",
            "invokestatic py2apk/submit(Ljava/lang/Runnable;)V",
            "java/util/concurrent/atomic/AtomicBoolean/compareAndSet(ZZ)Z",
            "new java/lang/IllegalStateException",
            'ldc "asynchronous generator is already running"',
            "java/util/concurrent/atomic/AtomicBoolean/set(Z)V",
            "py2apk/Promise/complete(Ljava/lang/Object;)V",
            "py2apk/Promise/fail(Ljava/lang/Throwable;)V",
            "py2apk/Promise/get()Ljava/lang/Object;",
            "new java/util/NoSuchElementException",
            "invokespecial java/util/NoSuchElementException/<init>()V",
            "putfield Host/base I",
        ):
            self.assertIn(needle, generator)
        self.assertIn(
            "checkcast java/lang/Integer\n    invokevirtual java/lang/Integer/intValue()I",
            generator,
        )
        self.assertNotIn(".implements java/util/Iterator", generator)

    def test_lowers_user_async_iterator_and_bridge(self) -> None:
        host = _compiled_host_output(_USER_ITERATOR_SOURCE)
        for needle in (
            ".implements py2apk/AsyncIterator",
            ".implements py2apk/AsyncIterable",
            ".method public __aiter__()LHost;",
            ".method public __aiter__()Lpy2apk/AsyncIterator;",
            "invokevirtual Host/__aiter__()LHost;",
            "checkcast py2apk/AsyncIterator",
        ):
            self.assertIn(needle, host)

    def test_lowers_async_for_annotations_and_anext(self) -> None:
        source = """\
from collections.abc import AsyncIterator, AsyncIterable
from py2apk import Promise

async def numbers() -> AsyncIterator[int]:
    yield 1

async def consume(source: AsyncIterator[int], other: AsyncIterable[int]) -> int:
    total = 0
    async for item in source:
        total = total + item
    async for item in other:
        total = total + item
    gen = numbers()
    pending: Promise[int] = anext(gen)
    return await pending + total
"""
        outputs = _compiled_with_stdlib_outputs(source, promise=True)
        combined = "\n".join(outputs.values())
        for needle in (
            "invokeinterface py2apk/AsyncIterable/__aiter__()Lpy2apk/AsyncIterator; 1",
            "invokeinterface py2apk/AsyncIterator/__anext__()Lpy2apk/Promise; 1",
            "invokevirtual py2apk/Promise/get()Ljava/lang/Object;",
            ".catch java/util/NoSuchElementException",
            "checkcast java/lang/Integer",
            "invokevirtual java/lang/Integer/intValue()I",
            "Host$agen$1",
        ):
            self.assertIn(needle, combined)

    def test_sync_generator_exception_regression(self) -> None:
        source = _SYNC_GENERATOR_SOURCE
        outputs = _compiled_with_stdlib_outputs(source, promise=True)
        host = _compiled_host_output(source)
        combined = "\n".join(outputs.values())
        self.assertNotIn("java/lang/NoSuchElementException", combined)
        self.assertIn(".catch java/util/NoSuchElementException", host)
        _assert_checkcast_before_unbox(self, host)


class AsyncGeneratorJvmTests(unittest.TestCase):
    def test_jvm_round_trip_async_generators_and_anext(self) -> None:
        _run_jvm_case(
            self,
            _MAIN_SOURCE,
            [
                "1",
                "stop",
                "6",
                "6",
                "106",
                "1",
                "4",
                "100",
                "6",
                "6",
                "6",
                "12",
                "11",
                "12",
                "5",
                "3",
                "1",
            ],
        )


if __name__ == "__main__":
    unittest.main()
