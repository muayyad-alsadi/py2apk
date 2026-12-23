"""Tests for async def, await, Promise metadata, and Future narrowing."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

from _compile_helpers import (
    _assert_checkcast_before_unbox,
    _assert_positive_compile_cases,
    _assert_rejected_compile_cases,
    _compile_and_assemble,
    _compiled_host_output,
    _compiled_project_outputs,
    _compiled_with_stdlib_outputs,
    _run_verified_class,
)
from test_print_call_and_bytes_text import _find_jvm_tools

_LOWER_SOURCE = """\
from py2apk import Promise


class Host:
    base: int

    def __init__(self, base: int) -> None:
        self.base = base

    async def run(self, promise: Promise[int], delta: int) -> int:
        await pause()
        value = await promise
        self.base = self.base + delta
        return value + self.base


async def pause() -> None:
    return
"""

_POSITIVE_CASES = {
    "module_function": """\
async def answer(value: int) -> int:
    return value + 1
""",
    "class_method": """\
class Host:
    base: int

    def __init__(self, base: int) -> None:
        self.base = base

    async def add(self, delta: int) -> int:
        await pause()
        self.base = self.base + delta
        return self.base

async def pause() -> None:
    return
""",
    "promise_local_and_param": """\
from py2apk import Promise

async def helper(promise: Promise[int]) -> int:
    return await promise

async def caller() -> int:
    pending: Promise[int] = make(3)
    return await helper(pending)

async def make(value: int) -> int:
    return value
""",
    "promise_none": """\
from py2apk import Promise

async def none_work() -> None:
    return

async def use(promise: Promise[None]) -> int:
    await promise
    local: Promise[None] = none_work()
    await local
    return 1
""",
    "resolved_rejected": """\
from py2apk import Error, rejected, resolved

async def make() -> int:
    pending = resolved(4)
    try:
        await rejected(Error())
    except Error:
        return await pending
    return 0
""",
    "keyword_call": """\
async def pair(left: int, right: int) -> int:
    return left + right

async def caller() -> int:
    return await pair(right=2, left=3)
""",
    "await_control_flow": """\
from py2apk import Promise

async def flag() -> bool:
    return True

async def pause() -> None:
    return

async def run(promise: Promise[int]) -> int:
    total = 0
    if await flag():
        total = await promise
    values = [1, 2]
    for item in values:
        await pause()
        total = total + item
    try:
        total = await promise
    except:
        total = 0
    finally:
        await pause()
    return total
""",
    "future_narrowing": """\
from java.util.concurrent import FutureTask
from java.lang import Runnable
from typing import cast

class Noop(Runnable):
    def run(self) -> None:
        pass

async def read_str(task: FutureTask) -> str:
    return await task

async def read_int(task: FutureTask) -> int:
    value: int = await task
    return value

async def pass_int(value: int) -> int:
    return value + 1

async def call_arg(task: FutureTask) -> int:
    return await pass_int(await task)

async def cast_arg(task: FutureTask) -> int:
    return cast(int, await task)
""",
    "concurrent_fanout": """\
from py2apk import Promise

async def work(delay: int) -> int:
    return delay

async def run() -> int:
    first: Promise[int] = work(1)
    second: Promise[int] = work(2)
    return await first + await second
""",
}

_REJECTED_CASES = {
    "await_sync": (
        "def f() -> int:\n    return await g()\n",
        "await is only supported inside async def",
    ),
    "await_constructor": (
        "from py2apk import Promise\n\n"
        "class Host:\n"
        "    def __init__(self, promise: Promise) -> None:\n"
        "        await promise\n",
        "await is only supported inside async def",
    ),
    "await_lambda": (
        "from py2apk import Promise\n\n"
        "async def f(promise: Promise[int]) -> int:\n"
        "    callback = lambda: await promise\n"
        "    return 1\n",
        "await is only supported inside async def",
    ),
    "await_module": (
        "async def f() -> int:\n    return 1\n\nawait f()\n",
        "await is only supported inside async def",
    ),
    "await_nonpromise": (
        "async def f() -> int:\n    return await 1\n",
        "await requires a Promise or Future",
    ),
    "await_raw_promise": (
        "from py2apk import Promise\n\n"
        "async def f(pending: Promise) -> int:\n"
        "    return await pending\n",
        "await requires a Promise with known element type",
    ),
    "await_callable": (
        "from typing import Callable\n\n"
        "async def f() -> int:\n"
        "    callback: Callable[[], int] = lambda: 1\n"
        "    return await callback\n",
        "await requires a Promise or Future",
    ),
    "async_init": (
        "class Host:\n"
        "    async def __init__(self) -> None:\n"
        "        pass\n",
        "async def __init__ is unsupported",
    ),
    "decorated_async": (
        "from contextlib import contextmanager\n\n"
        "@contextmanager\n"
        "async def f() -> int:\n"
        "    return 1\n",
        "decorated async def is unsupported",
    ),
    "async_yield_from": (
        "async def f() -> int:\n    yield from g()\n",
        "yield from is unsupported",
    ),
    "stored_void": (
        "async def none_work() -> None:\n    return\n\n"
        "async def f() -> None:\n"
        "    value = await none_work()\n",
        "cannot store a void value",
    ),
    "mismatched_annotation": (
        "from py2apk import Promise\n\n"
        "async def one() -> int:\n    return 1\n\n"
        "async def f() -> None:\n"
        "    pending: Promise[str] = one()\n",
        "do not match the annotation",
    ),
    "missing_parameter_annotation": (
        "async def f(value) -> int:\n    return 1\n",
        "requires a type annotation",
    ),
    "rejected_unknown_local": (
        "from py2apk import Error, rejected\n\n"
        "async def f() -> int:\n"
        "    pending = rejected(Error())\n"
        "    return await pending\n",
        "await requires a Promise with known element type",
    ),
    "async_for": (
        "def f() -> None:\n"
        "    async for item in items():\n"
        "        pass\n",
        "async for is only supported inside async def",
    ),
}

_ASYNC_WITH_REJECTED_CASES = {
    "async_with_missing_enter": (
        "class Gate:\n"
        "    def __exit__(self, exc_type: BaseException | None, "
        "exc_value: BaseException | None, traceback: object) -> bool:\n"
        "        return False\n\n"
        "async def f() -> None:\n"
        "    async with Gate():\n"
        "        pass\n",
        "requires __aenter__",
    ),
    "async_with_missing_exit": (
        "class Gate:\n"
        "    async def __aenter__(self) -> int:\n"
        "        return 1\n\n"
        "async def f() -> None:\n"
        "    async with Gate():\n"
        "        pass\n",
        "requires __aexit__",
    ),
    "async_with_sync_enter": (
        "class Gate:\n"
        "    def __aenter__(self) -> int:\n"
        "        return 1\n"
        "    async def __aexit__(self, exc_type: BaseException | None, "
        "exc_value: BaseException | None, traceback: object) -> bool:\n"
        "        return False\n\n"
        "async def f() -> None:\n"
        "    async with Gate():\n"
        "        pass\n",
        "requires async def __aenter__",
    ),
    "async_with_arity": (
        "class Gate:\n"
        "    async def __aenter__(self, extra: int) -> int:\n"
        "        return 1\n"
        "    async def __aexit__(self, exc_type: BaseException | None, "
        "exc_value: BaseException | None, traceback: object) -> bool:\n"
        "        return False\n\n"
        "async def f() -> None:\n"
        "    async with Gate():\n"
        "        pass\n",
        "requires async def __aenter__",
    ),
    "async_with_exit_arity": (
        "class Gate:\n"
        "    async def __aenter__(self) -> int:\n"
        "        return 1\n"
        "    async def __aexit__(self, exc_type: BaseException | None, "
        "exc_value: BaseException | None) -> bool:\n"
        "        return False\n\n"
        "async def f() -> None:\n"
        "    async with Gate():\n"
        "        pass\n",
        "__aexit__",
    ),
    "async_with_sync_only": (
        "class Gate:\n"
        "    def __enter__(self) -> int:\n"
        "        return 1\n"
        "    def __exit__(self, exc_type: BaseException | None, "
        "exc_value: BaseException | None, traceback: object) -> bool:\n"
        "        return False\n\n"
        "async def f() -> None:\n"
        "    async with Gate():\n"
        "        pass\n",
        "use with",
    ),
    "async_with_star_exit": (
        "class Gate:\n"
        "    async def __aenter__(self) -> int:\n"
        "        return 1\n"
        "    async def __aexit__(self, *args: object) -> bool:\n"
        "        return False\n\n"
        "async def f() -> None:\n"
        "    async with Gate():\n"
        "        pass\n",
        "async with requires async def __aexit__",
    ),
    "async_with_outside_async": (
        "class Gate:\n"
        "    async def __aenter__(self) -> int:\n"
        "        return 1\n"
        "    async def __aexit__(self, exc_type: BaseException | None, "
        "exc_value: BaseException | None, traceback: object) -> bool:\n"
        "        return False\n\n"
        "def f() -> None:\n"
        "    async with Gate():\n"
        "        pass\n",
        "async with is only supported inside async def",
    ),
}

_MAIN_SOURCE = """\
from py2apk import Error, Promise, rejected, resolved
from java.lang import Runnable, Thread
from math import sqrt
from java.util.concurrent import FutureTask


class Noop(Runnable):
    def run(self) -> None:
        pass


class Counter:
    base: int

    def __init__(self, base: int) -> None:
        self.base = base

    async def add(self, delta: int) -> int:
        await ping()
        self.base = self.base + delta
        return self.base


class BaseGreeter:
    def greet(self, name: str) -> str:
        return "hi " + name


class AsyncGreeter(BaseGreeter):
    async def greet_async(self, name: str) -> str:
        return super().greet(name)


class Wide:
    ratio: double
    stamp: long

    async def store(self, ratio: double, stamp: long) -> double:
        self.ratio = ratio
        self.stamp = stamp
        return self.ratio


async def ping() -> int:
    return 1


async def value() -> int:
    return 7


async def text() -> str:
    return "str"


async def none_fall() -> None:
    await ping()


async def none_return() -> None:
    await ping()
    return


async def nested() -> int:
    return (await ping()) + (await value())


async def boom() -> int:
    raise Error()


async def caught() -> str:
    try:
        return str(await boom())
    except Error:
        return "caught"


async def reject_check() -> str:
    try:
        await rejected(Error())
    except Error:
        return "rejected"
    return "missed"


async def future_str(task: FutureTask) -> str:
    return await task


async def future_int(task: FutureTask) -> int:
    return await task


async def accept_int(value: int) -> int:
    return value + 1


async def future_call(task: FutureTask) -> int:
    return await accept_int(await task)


async def future_cast(task: FutureTask) -> int:
    from typing import cast
    return cast(int, await task)


async def spin() -> int:
    Thread.sleep(400)
    return 1


async def fanout() -> int:
    first = spin()
    second = spin()
    return await first + await second


def gen_count() -> int:
    yield 5


def main(args: list[str]) -> None:
    print(value().get())
    print(text().get())
    none_fall().get()
    none_return().get()
    print(nested().get())
    print(caught().get())
    print(reject_check().get())
    counter = Counter(10)
    print(counter.add(2).get())
    print(counter.base)
    pending: Promise[int] = resolved(8)
    print(pending.get())
    first = FutureTask(Noop(), "ok")
    first.run()
    print(future_str(first).get())
    second = FutureTask(Noop(), 9)
    second.run()
    print(future_int(second).get())
    third = FutureTask(Noop(), 10)
    third.run()
    print(future_call(third).get())
    fourth = FutureTask(Noop(), 11)
    fourth.run()
    print(future_cast(fourth).get())
    print(gen_count().next())
    values = [1, 2]
    values.append(3)
    print(values[0])
    print(AsyncGreeter().greet_async("x").get())
    wide = Wide()
    print(wide.store(sqrt(4.0), 3).get())
"""

_DRIVER_SOURCE = """\
public class Driver {
    public static void main(String[] args) {
        long start = System.nanoTime();
        Object value = Main.fanout().get();
        long elapsed = (System.nanoTime() - start) / 1000000L;
        System.out.println(value + " " + elapsed);
    }
}
"""


class AsyncAwaitCompileTests(unittest.TestCase):
    def test_lowers_async_wrapper_and_task_body(self) -> None:
        outputs = _compiled_with_stdlib_outputs(_LOWER_SOURCE, promise=True)
        self.assertIn("Host.j", outputs)
        self.assertIn("Host$Host.j", outputs)
        self.assertIn("Host$async$1.j", outputs)
        self.assertIn("Host$Host$async$1.j", outputs)
        module = outputs["Host.j"]
        owner = outputs["Host$Host.j"]
        task = outputs["Host$Host$async$1.j"]
        self.assertIn(
            ".method public static pause()Lpy2apk/Promise;", module
        )
        self.assertIn(
            ".method public run(Lpy2apk/Promise;I)Lpy2apk/Promise;", owner
        )
        self.assertIn("new py2apk/Promise", owner)
        self.assertIn("invokestatic py2apk/submit(Ljava/lang/Runnable;)V", owner)
        self.assertIn(".implements java/lang/Runnable", task)
        self.assertIn('.field private "$promise" Lpy2apk/Promise;', task)
        self.assertIn('.field private "$self" LHost/Host;', task)
        self.assertIn('.field private "promise" Lpy2apk/Promise;', task)
        self.assertIn('.field private "delta" I', task)
        self.assertIn(".method private $body()I", task)
        self.assertIn(".catch java/lang/Throwable", task)
        self.assertIn("invokestatic py2apk/submit(Ljava/lang/Runnable;)V", owner)
        self.assertIn("py2apk/Promise/complete(Ljava/lang/Object;)V", task)
        self.assertIn("py2apk/Promise/fail(Ljava/lang/Throwable;)V", task)
        self.assertIn(
            "checkcast java/lang/Integer\n"
            "    invokevirtual java/lang/Integer/intValue()I",
            task,
        )
        self.assertIn("getfield Host/Host/base I", task)
        self.assertIn("putfield Host/Host/base I", task)

    def test_positive_compile_table(self) -> None:
        _assert_positive_compile_cases(self, _POSITIVE_CASES)

    def test_rejection_table(self) -> None:
        _assert_rejected_compile_cases(self, _REJECTED_CASES)

    def test_async_with_rejection_table(self) -> None:
        _assert_rejected_compile_cases(self, _ASYNC_WITH_REJECTED_CASES)

    def test_generator_and_list_unboxing_checkcast(self) -> None:
        source = """\
def gen() -> int:
    yield 1

def use_gen() -> int:
    return gen().next()

def read() -> int:
    values = [1, 2]
    values.append(3)
    return values[0]
"""
        reader = _compiled_host_output(source)
        self.assertGreaterEqual(reader.count("checkcast java/lang/Integer"), 1)
        self.assertGreaterEqual(
            reader.count("invokevirtual java/lang/Integer/intValue()I"), 1
        )
        _assert_checkcast_before_unbox(self, reader)

    def test_cross_file_async_calls_and_inline_imports(self) -> None:
        helper = """\
async def value() -> int:
    return 5

class Worker:
    base: int

    def __init__(self, base: int) -> None:
        self.base = base

    async def calc(self, x: int) -> int:
        return self.base + x + await value()
"""
        caller = """\
from Helper import Worker
from Helper import value as load_value

async def use(worker: Worker) -> int:
    return await worker.calc(2)

async def inline() -> int:
    from Helper import value
    return await value()

async def top() -> int:
    return await load_value()
"""
        task_text = _compiled_project_outputs(
            {"Helper.py": helper, "Main.py": caller}
        )
        self.assertIn(
            "invokevirtual Helper/Worker/calc(I)Lpy2apk/Promise;", task_text
        )
        self.assertIn("invokestatic Helper/value()Lpy2apk/Promise;", task_text)


class AsyncAwaitJvmTests(unittest.TestCase):
    def test_jvm_round_trip_async_and_future(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, javac_bin, java_bin = tools
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            classes = _compile_and_assemble(
                root, {"Main.py": _MAIN_SOURCE}, jasmin_jar, java_bin
            )
            result = _run_verified_class(java_bin, classes, "Main")
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                result.stdout.splitlines(),
                [
                    "7",
                    "str",
                    "8",
                    "caught",
                    "rejected",
                    "12",
                    "12",
                    "8",
                    "ok",
                    "9",
                    "11",
                    "11",
                    "5",
                    "1",
                    "hi x",
                    "2.0",
                ],
            )
            driver = root / "Driver.java"
            _ = driver.write_text(_DRIVER_SOURCE, encoding="utf-8")
            compiled = subprocess.run(  # noqa: S603
                [javac_bin, "-cp", str(classes), str(driver), "-d", str(classes)],
                check=False,
                capture_output=True,
                text=True,
            )
            if compiled.returncode != 0:
                raise AssertionError(compiled.stderr)
            timed = _run_verified_class(java_bin, classes, "Driver")
            value, elapsed_text = timed.stdout.split()
            elapsed = int(elapsed_text)
            self.assertEqual(value, "2")
            self.assertGreaterEqual(elapsed, 250)
            self.assertLess(elapsed, 750)


if __name__ == "__main__":
    unittest.main()
