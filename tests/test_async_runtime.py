"""Tests for Promise, the shared daemon executor, and async runtime interfaces."""

from __future__ import annotations

import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _compile_helpers import (
    _compile_and_assemble,
    _compiled_with_stdlib,
)
from test_print_call_and_bytes_text import _find_jvm_tools

from Py2APK.cli_compile import _needs_runtime
from Py2APK.compiler_j import JasminCompilerError
from Py2APK.stdlib_cache import ensure_stdlib_jasmin

_REQUIRED_STDLIB_LIST = {
    "py2apk.j",
    "Error.j",
    "Promise.j",
    "AsyncIterator.j",
    "AsyncIterable.j",
    "py2apk$DaemonFactory.j",
    "py2apk$ExecutorHolder.j",
}

_RUNTIME_CLASSES_IN_CATALOG = {
    "java/lang/Object",
    "java/lang/Thread",
    "java/lang/Runnable",
    "java/lang/NullPointerException",
    "java/lang/RuntimeException",
    "java/util/NoSuchElementException",
    "java/util/concurrent/ThreadFactory",
    "java/util/concurrent/Executor",
    "java/util/concurrent/ExecutorService",
    "java/util/concurrent/Future",
    "java/util/concurrent/Executors",
    "java/util/concurrent/Semaphore",
    "java/util/concurrent/atomic/AtomicBoolean",
}

_RUNTIME_METHODS_IN_CATALOG = {
    ("java/util/concurrent/Semaphore", "<init>", "I", "V", 0, "invokespecial"),
    ("java/util/concurrent/Semaphore", "<init>", "IZ", "V", 0, "invokespecial"),
    ("java/util/concurrent/Semaphore", "acquire", "", "V", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "acquireUninterruptibly", "", "V", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "availablePermits", "", "I", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "tryAcquire", "", "Z", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "release", "", "V", 0, "invokevirtual"),
    ("java/lang/NullPointerException", "<init>", "Ljava/lang/String;", "V", 0, "invokespecial"),
    ("java/util/NoSuchElementException", "<init>", "", "V", 0, "invokespecial"),
    (
        "java/util/concurrent/atomic/AtomicBoolean",
        "<init>",
        "Z",
        "V",
        0,
        "invokespecial",
    ),
    (
        "java/util/concurrent/atomic/AtomicBoolean",
        "compareAndSet",
        "ZZ",
        "Z",
        0,
        "invokevirtual",
    ),
    ("java/util/concurrent/atomic/AtomicBoolean", "get", "", "Z", 0, "invokevirtual"),
    (
        "java/lang/Thread",
        "<init>",
        "Ljava/lang/Runnable;",
        "V",
        0,
        "invokespecial",
    ),
    ("java/lang/Thread", "setDaemon", "Z", "V", 0, "invokevirtual"),
    (
        "java/util/concurrent/Executors",
        "newCachedThreadPool",
        "Ljava/util/concurrent/ThreadFactory;",
        "Ljava/util/concurrent/ExecutorService;",
        1,
        "invokestatic",
    ),
    (
        "java/util/concurrent/Executor",
        "execute",
        "Ljava/lang/Runnable;",
        "V",
        0,
        "invokeinterface",
    ),
    (
        "java/util/concurrent/ThreadFactory",
        "newThread",
        "Ljava/lang/Runnable;",
        "Ljava/lang/Thread;",
        0,
        "invokeinterface",
    ),
    (
        "java/util/concurrent/Future",
        "get",
        "",
        "Ljava/lang/Object;",
        0,
        "invokeinterface",
    ),
}


_BOX_SOURCE = (
    "from py2apk import Error, Promise, rejected, resolved\n\n"
    "class Host:\n"
    "    def box(self, promise: Promise) -> Promise:\n"
    "        promise.complete(1)\n"
    "        return resolved(True)\n\n"
    "    def fail(self, promise: Promise) -> Promise:\n"
    "        return rejected(Error())\n"
)

_BOX_NEEDLES = (
    "invokestatic java/lang/Integer/valueOf(I)Ljava/lang/Integer;",
    "invokevirtual py2apk/Promise/complete(Ljava/lang/Object;)V",
    "invokestatic py2apk/resolved(Ljava/lang/Object;)Lpy2apk/Promise;",
    "invokestatic java/lang/Boolean/valueOf(Z)Ljava/lang/Boolean;",
    "invokestatic py2apk/rejected(Ljava/lang/Throwable;)Lpy2apk/Promise;",
)


_MAIN_SOURCE = """\
from py2apk import Error, Promise, rejected, resolved, submit
from java.lang import Runnable, Thread


class Waiter(Runnable):
    promise: Promise
    done: Promise

    def __init__(self, promise: Promise, done: Promise) -> None:
        self.promise = promise
        self.done = done

    def run(self) -> None:
        print(self.promise.get())
        self.done.complete(None)


class Inner(Runnable):
    result: Promise

    def __init__(self, result: Promise) -> None:
        self.result = result

    def run(self) -> None:
        Thread.sleep(20)
        self.result.complete("nested")


class Outer(Runnable):
    done: Promise

    def __init__(self, done: Promise) -> None:
        self.done = done

    def run(self) -> None:
        inner = Promise()
        submit(Inner(inner))
        value = inner.get()
        print(value)
        self.done.complete(None)


class Worker(Runnable):
    done: Promise

    def __init__(self, done: Promise) -> None:
        self.done = done

    def run(self) -> None:
        print("worker")
        self.done.complete(None)


def main(args: list[str]) -> None:
    first = Promise()
    print(first.is_done())
    first.complete(None)
    print(first.is_done())
    print(first.get())
    value = Promise()
    value.complete(1)
    print(value.get())
    value.complete("second")
    print(value.get())
    failed = Promise()
    failed.fail(Error())
    failed.complete("late")
    try:
        failed.get()
    except Error:
        print("fail-wins")
    ready = resolved("ready")
    print(ready.get())
    bad = rejected(Error())
    try:
        bad.get()
    except Error:
        print("rejected")
    shared = Promise()
    d1 = Promise()
    d2 = Promise()
    submit(Waiter(shared, d1))
    submit(Waiter(shared, d2))
    shared.complete("fanout")
    d1.get()
    d2.get()
    nested_done = Promise()
    submit(Outer(nested_done))
    nested_done.get()
    w1 = Promise()
    w2 = Promise()
    submit(Worker(w1))
    submit(Worker(w2))
    w1.get()
    w2.get()
    print("done")
"""


class AsyncRuntimeCompileTests(unittest.TestCase):
    def test_failed_or_old_stdlib_build_is_built_again(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            sources = Path(temporary) / "stdlib"
            sources.mkdir()
            module = sources / "small.py"
            cache = Path(temporary) / "stdlib_j"
            _ = module.write_text("def f() -> int:\n    return missing\n")
            for _attempt in range(2):
                with self.assertRaises(JasminCompilerError):
                    _ = ensure_stdlib_jasmin(cache, sources)
            _ = module.write_text("def f() -> int:\n    return 1\n")
            _ = ensure_stdlib_jasmin(cache, sources)
            output = cache / "small.j"
            built = output.stat().st_mtime_ns
            _ = ensure_stdlib_jasmin(cache, sources)
            self.assertEqual(output.stat().st_mtime_ns, built)
            with mock.patch(
                "Py2APK.stdlib_cache.compiler_stamp", return_value="other"
            ):
                _ = ensure_stdlib_jasmin(cache, sources)
            self.assertGreater(output.stat().st_mtime_ns, built)

    def test_stdlib_cache_writes_all_runtime_classes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / "stdlib_j"
            _ = ensure_stdlib_jasmin(cache=cache)
            listed = set(
                (cache / "py2apk.j.list").read_text(encoding="utf-8").splitlines()
            )
            self.assertTrue(listed >= _REQUIRED_STDLIB_LIST, listed)

            promise = (cache / "Promise.j").read_text(encoding="utf-8")
            self.assertIn(".class public py2apk/Promise", promise)
            self.assertIn(".method public <init>()V", promise)
            self.assertIn(".method public complete(Ljava/lang/Object;)V", promise)
            self.assertIn(".method public fail(Ljava/lang/Throwable;)V", promise)
            self.assertIn(".method public get()Ljava/lang/Object;", promise)
            self.assertIn(".method public is_done()Z", promise)
            self.assertIn(
                "invokevirtual java/util/concurrent/Semaphore/acquireUninterruptibly()V",
                promise,
            )
            self.assertIn(
                "invokevirtual java/util/concurrent/atomic/AtomicBoolean/get()Z",
                promise,
            )
            self.assertIn('"published" Ljava/util/concurrent/atomic/AtomicBoolean;', promise)
            self.assertNotIn("availablePermits", promise)

            module = (cache / "py2apk.j").read_text(encoding="utf-8")
            self.assertIn(
                ".method public static executor()Ljava/util/concurrent/ExecutorService;",
                module,
            )
            self.assertIn(
                "getstatic py2apk$ExecutorHolder/instance "
                "Ljava/util/concurrent/ExecutorService;",
                module,
            )
            self.assertIn(
                ".method public static resolved(Ljava/lang/Object;)Lpy2apk/Promise;",
                module,
            )
            self.assertIn(
                ".method public static rejected(Ljava/lang/Throwable;)Lpy2apk/Promise;",
                module,
            )
            self.assertIn(".method public static submit(Ljava/lang/Runnable;)V", module)

            iterator = (cache / "AsyncIterator.j").read_text(encoding="utf-8")
            iterable = (cache / "AsyncIterable.j").read_text(encoding="utf-8")
            self.assertIn(".interface public abstract py2apk/AsyncIterator", iterator)
            self.assertIn(".method public abstract __anext__()Lpy2apk/Promise;", iterator)
            self.assertIn(".interface public abstract py2apk/AsyncIterable", iterable)
            self.assertIn(
                ".method public abstract __aiter__()Lpy2apk/AsyncIterator;",
                iterable,
            )

            holder = (cache / "py2apk$ExecutorHolder.j").read_text(encoding="utf-8")
            self.assertIn(
                "java/util/concurrent/Executors/newCachedThreadPool"
                "(Ljava/util/concurrent/ThreadFactory;)"
                "Ljava/util/concurrent/ExecutorService;",
                holder,
            )
            factory = (cache / "py2apk$DaemonFactory.j").read_text(encoding="utf-8")
            self.assertIn(".implements java/util/concurrent/ThreadFactory", factory)
            self.assertIn(
                ".method public newThread(Ljava/lang/Runnable;)Ljava/lang/Thread;",
                factory,
            )
            self.assertIn("invokevirtual java/lang/Thread/setDaemon(Z)V", factory)

    def test_runtime_catalog_has_required_classes_interfaces_and_methods(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / "stdlib_j"
            _ = ensure_stdlib_jasmin(cache=cache)
            connection = sqlite3.connect(cache / "jars.db")
            try:
                classes = {
                    str(row[0])
                    for row in connection.execute("SELECT internal FROM classes")
                }
                self.assertTrue(classes >= _RUNTIME_CLASSES_IN_CATALOG, classes)
                interfaces = {
                    (str(row[0]), str(row[1]))
                    for row in connection.execute(
                        "SELECT owner, interface FROM class_interfaces"
                    )
                }
                self.assertIn(
                    (
                        "java/util/concurrent/ExecutorService",
                        "java/util/concurrent/Executor",
                    ),
                    interfaces,
                )
                methods = {
                    (str(row[0]), str(row[1]), str(row[2]), str(row[3]), int(row[4]), str(row[5]))
                    for row in connection.execute(
                        "SELECT owner, name, params, result, is_static, opcode "
                        "FROM methods"
                    )
                }
                self.assertTrue(methods >= _RUNTIME_METHODS_IN_CATALOG, methods)
            finally:
                connection.close()

    def test_primitive_arguments_box_for_object_parameters(self) -> None:
        jasmin = _compiled_with_stdlib(_BOX_SOURCE, promise=True)
        for needle in _BOX_NEEDLES:
            self.assertIn(needle, jasmin)

    def test_needs_runtime_detects_async_nodes(self) -> None:
        cases = {
            "async_function": (
                "async def f() -> None:\n    pass\n",
                True,
            ),
            "await_expression": (
                "def f() -> None:\n    await g()\n",
                True,
            ),
            "async_for": (
                "async def f() -> None:\n    async for item in g():\n        pass\n",
                True,
            ),
            "plain_function": (
                "def f() -> int:\n    return 1\n",
                False,
            ),
            "plain_class": (
                "class Host:\n    def run(self) -> None:\n        pass\n",
                False,
            ),
            "for_loop": (
                "def f(items: list[str]) -> None:\n    for item in items:\n        pass\n",
                True,
            ),
        }
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for label, (source, expected) in cases.items():
                with self.subTest(case=label):
                    path = root / f"{label}.py"
                    _ = path.write_text(source, encoding="utf-8")
                    self.assertEqual(_needs_runtime(path), expected)


class AsyncRuntimeJvmTests(unittest.TestCase):
    def test_jvm_round_trip_promise_executor_and_workers(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, _javac_bin, java_bin = tools
        with tempfile.TemporaryDirectory() as temporary:
            classes = _compile_and_assemble(
                Path(temporary), {"Main.py": _MAIN_SOURCE}, jasmin_jar, java_bin
            )
            result = subprocess.run(  # noqa: S603
                [java_bin, "-Xverify:all", "-cp", str(classes), "Main"],
                check=True,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                result.stdout.splitlines(),
                [
                    "False",
                    "True",
                    "None",
                    "1",
                    "1",
                    "fail-wins",
                    "ready",
                    "rejected",
                    "fanout",
                    "fanout",
                    "nested",
                    "worker",
                    "worker",
                    "done",
                ],
            )

    def test_jvm_round_trip_interrupted_and_null_failures(self) -> None:
        source = """\\
from py2apk import Promise, rejected, resolved, submit
from java.lang import NullPointerException, Runnable, Thread

class InterruptedReader(Runnable):
    done: Promise

    def __init__(self, done: Promise) -> None:
        self.done = done

    def run(self) -> None:
        Thread.currentThread().interrupt()
        ready = resolved("ready")
        print(ready.get())
        print(Thread.currentThread().isInterrupted())
        self.done.complete(None)

def main(args: list[str]) -> None:
    done = Promise()
    submit(InterruptedReader(done))
    done.get()
    try:
        rejected(None)
        print("missed")
    except NullPointerException:
        print("rejected-null")
    failed = Promise()
    try:
        failed.fail(None)
        print("missed")
    except NullPointerException:
        print("fail-null")
    print("done")
"""
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, _javac_bin, java_bin = tools
        with tempfile.TemporaryDirectory() as temporary:
            classes = _compile_and_assemble(
                Path(temporary), {"Main.py": source}, jasmin_jar, java_bin
            )
            result = subprocess.run(  # noqa: S603
                [java_bin, "-Xverify:all", "-cp", str(classes), "Main"],
                check=True,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                result.stdout.splitlines(),
                ["ready", "True", "rejected-null", "fail-null", "done"],
            )


if __name__ == "__main__":
    unittest.main()
