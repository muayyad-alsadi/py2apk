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
    _run_verified_class,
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
            self.assertIn("java/util/concurrent/ThreadPoolExecutor", holder)
            self.assertIn("py2apk$PoolQueue", holder)
            self.assertIn("py2apk$PoolReject", holder)
            self.assertIn("py2apk$WarmUp", holder)
            factory = (cache / "py2apk$DaemonFactory.j").read_text(encoding="utf-8")
            self.assertIn(".implements java/util/concurrent/ThreadFactory", factory)
            self.assertIn(
                ".method public newThread(Ljava/lang/Runnable;)Ljava/lang/Thread;",
                factory,
            )
            self.assertIn("py2apk$PoolThread", factory)
            pool_thread = (cache / "py2apk$PoolThread.j").read_text(encoding="utf-8")
            self.assertIn("invokevirtual java/lang/Thread/setDaemon(Z)V", pool_thread)
            self.assertTrue((cache / "py2apk$LooperHolder.j").is_file())
            self.assertTrue((cache / "py2apk$ErrorReaper.j").is_file())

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

    def test_pool_shape_warmup_reaper_and_run_guard(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, javac_bin, java_bin = tools
        sync_only_src = """\
from contextlib import nullcontext


def main(args: list[str]) -> None:
    with nullcontext("ok") as value:
        print(value)
"""
        async_src = """\
import asyncio
from collections.abc import AsyncIterator
from java.lang import Thread
from java.util.concurrent import Semaphore as JavaSemaphore
from py2apk import Promise

TAG: int = 123


async def noop() -> int:
    return TAG


async def blocker(started: JavaSemaphore, gate: JavaSemaphore) -> int:
    started.release()
    gate.acquireUninterruptibly()
    return 1


async def gen_same_thread(expected: Thread) -> AsyncIterator[int]:
    try:
        if Thread.currentThread() is not expected:
            raise RuntimeError("gen step 1 wrong thread")
        yield 1
        if Thread.currentThread() is not expected:
            raise RuntimeError("gen step 2 wrong thread")
        yield 2
        if Thread.currentThread() is not expected:
            raise RuntimeError("gen step 3 wrong thread")
        yield 3
    finally:
        if Thread.currentThread() is not expected:
            raise RuntimeError("gen finally wrong thread")


async def check_async_for_direct() -> int:
    me = Thread.currentThread()
    total = 0
    async for item in gen_same_thread(me):
        total = total + item
        if item == 2:
            break
    return total


async def nested_run() -> str:
    try:
        _ = asyncio.run(noop())
        return "missed"
    except RuntimeError as err:
        return str(err)


async def fail_bg(tag: str) -> None:
    raise RuntimeError(tag)


def start_detached() -> None:
    fail_bg("detached-direct")
    asyncio.create_task(fail_bg("detached-create-task"))


def start_unawaited() -> Promise:
    return fail_bg("reaped-promise")
"""
        sync_probe_java = """\
public class SyncProbe {
    public static void main(String[] args) throws Exception {
        Main.main(new String[0]);
        Thread.sleep(50);
        int n = 0;
        for (Thread t : Thread.getAllStackTraces().keySet()) {
            if (t.isAlive() && t.getName().startsWith("py2apk-")) {
                n++;
            }
        }
        System.out.println("pool=" + n);
    }
}
"""
        async_probe_java = """\
import java.util.concurrent.Semaphore;
import java.util.concurrent.ThreadPoolExecutor;
import py2apk.Promise;

public class AsyncProbe {
    private static int countPoolThreads() {
        int n = 0;
        for (Thread t : Thread.getAllStackTraces().keySet()) {
            if (t.isAlive() && t.getName().startsWith("py2apk-")) {
                n++;
            }
        }
        return n;
    }

    public static void main(String[] args) throws Exception {
        // Touch Main.TAG to trigger Main.<clinit> before any async call.
        System.out.println("tag=" + Main.TAG);
        long deadline = System.currentTimeMillis() + 1500;
        int ready = 0;
        while (System.currentTimeMillis() < deadline) {
            ready = countPoolThreads();
            if (ready >= 4) {
                break;
            }
            Thread.sleep(10);
        }
        System.out.println("ready=" + ready);

        // Pool shape: 30 blocking tasks -> 16 active, 14 queued, shrink to 4.
        ThreadPoolExecutor exec = (ThreadPoolExecutor) py2apk.executor();
        Semaphore started = new Semaphore(0);
        Semaphore gate = new Semaphore(0);
        Promise[] tasks = new Promise[30];
        for (int i = 0; i < 30; i++) {
            tasks[i] = Main.blocker(started, gate);
        }
        for (int i = 0; i < 16; i++) {
            started.acquire();
        }
        Thread.sleep(50);
        int burstThreads = exec.getPoolSize();
        int queued = exec.getQueue().size();
        System.out.println("burst=" + burstThreads + " queued=" + queued);
        gate.release(30);
        for (int i = 0; i < 30; i++) {
            tasks[i].get();
        }
        long shrinkDeadline = System.currentTimeMillis() + 2000;
        int after = exec.getPoolSize();
        while (System.currentTimeMillis() < shrinkDeadline) {
            after = exec.getPoolSize();
            if (after == 4) {
                break;
            }
            Thread.sleep(20);
        }
        System.out.println("after=" + after);

        // async for direct step + implicit aclose on same thread.
        System.out.println("afor=" + Main.check_async_for_direct().get());

        // asyncio.run on a pool thread raises CPython RuntimeError.
        System.out.println("nested=" + Main.nested_run().get());

        // Detached and GC-reaped unobserved errors print to stderr.
        Main.start_detached();
        Promise p = Main.start_unawaited();
        long waitFail = System.currentTimeMillis() + 1000;
        while (!p.is_done() && System.currentTimeMillis() < waitFail) {
            Thread.sleep(5);
        }
        p = null;
        for (int i = 0; i < 20; i++) {
            System.gc();
            Thread.sleep(30);
        }
    }
}
"""
        # 1. Sync-only program with contextlib.nullcontext starts 0 pool threads.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            classes = _compile_and_assemble(
                root, {"Main.py": sync_only_src}, jasmin_jar, java_bin
            )
            probe = root / "SyncProbe.java"
            _ = probe.write_text(sync_probe_java, encoding="utf-8")
            compiled = subprocess.run(  # noqa: S603
                [javac_bin, "-cp", str(classes), str(probe), "-d", str(classes)],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            res = subprocess.run(  # noqa: S603
                [java_bin, "-Xverify:all", "-cp", str(classes), "SyncProbe"],
                check=False,
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stderr, "")
            self.assertEqual(res.stdout.splitlines(), ["ok", "pool=0"])

        # 2. Async program: warm-up, shape, direct async for, nested run, reaper.
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            classes = _compile_and_assemble(
                root, {"Main.py": async_src}, jasmin_jar, java_bin
            )
            probe = root / "AsyncProbe.java"
            _ = probe.write_text(async_probe_java, encoding="utf-8")
            compiled = subprocess.run(  # noqa: S603
                [javac_bin, "-cp", str(classes), str(probe), "-d", str(classes)],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            res = subprocess.run(  # noqa: S603
                [
                    java_bin,
                    "-Xverify:all",
                    "-Dpy2apk.pool.idle_ms=150",
                    "-cp",
                    str(classes),
                    "AsyncProbe",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(
                res.stdout.splitlines(),
                [
                    "tag=123",
                    "ready=4",
                    "burst=16 queued=14",
                    "after=4",
                    "afor=3",
                    "nested=asyncio.run() cannot be called from a running event loop",
                ],
            )
            self.assertIn("detached-direct", res.stderr)
            self.assertIn("detached-create-task", res.stderr)
            self.assertIn("reaped-promise", res.stderr)

    def test_deadlock_suite_and_deep_help_stack(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, javac_bin, java_bin = tools
        suite_src = """\
import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing
from py2apk import Promise


async def leaf(x: int) -> int:
    return x + 1


async def foo(base: int) -> int:
    vals = await asyncio.gather(
        leaf(base),
        leaf(base + 1),
        leaf(base + 2),
        leaf(base + 3),
        leaf(base + 4),
        leaf(base + 5),
        leaf(base + 6),
        leaf(base + 7),
        leaf(base + 8),
        leaf(base + 9),
    )
    total = 0
    for v in vals:
        total = total + v
    return total


async def test_foo_burst(copies: int) -> int:
    tasks: list[Promise[int]] = []
    for i in range(copies):
        tasks.append(foo(i))
    total = 0
    for t in tasks:
        total = total + await t
    return total


async def nums(n: int) -> AsyncIterator[int]:
    for i in range(n):
        yield i


async def afor_and_anext_worker(n: int) -> int:
    total = 0
    async for v in nums(n):
        total = total + v
    g = nums(1)
    first = await anext(g, -1)
    second = await anext(g, -1)
    return total + first + second


async def afor_break_worker() -> int:
    total = 0
    async for v in nums(5):
        total = total + v
        if v == 1:
            break
    return total


async def aclose_worker() -> int:
    g = nums(5)
    v = await anext(g)
    await g.aclose()
    return v


async def aclosing_worker() -> int:
    total = 0
    async with aclosing(nums(5)) as g:
        async for v in g:
            total = total + v
            if v == 2:
                break
    return total


async def test_generators() -> int:
    t1: list[Promise[int]] = []
    t2: list[Promise[int]] = []
    t3: list[Promise[int]] = []
    t4: list[Promise[int]] = []
    for _ in range(40):
        t1.append(afor_and_anext_worker(3))
        t2.append(afor_break_worker())
        t3.append(aclose_worker())
        t4.append(aclosing_worker())
    s = 0
    for t in t1:
        s = s + await t
    for t in t2:
        s = s + await t
    for t in t3:
        s = s + await t
    for t in t4:
        s = s + await t
    return s


async def c4(x: int) -> int:
    return x + 1


async def c3(x: int) -> int:
    return await c4(x + 1)


async def c2(x: int) -> int:
    return await c3(x + 1)


async def c1(x: int) -> int:
    return await c2(x + 1)


async def gather_level3(x: int) -> int:
    vals = await asyncio.gather(leaf(x), leaf(x + 1))
    return vals[0] + vals[1]


async def gather_level2(x: int) -> int:
    vals = await asyncio.gather(gather_level3(x), gather_level3(x + 2))
    return vals[0] + vals[1]


async def gather_level1(x: int) -> int:
    vals = await asyncio.gather(gather_level2(x), gather_level2(x + 4))
    return vals[0] + vals[1]


async def test_chains_and_nested_gather() -> int:
    tasks: list[Promise[int]] = []
    for i in range(100):
        tasks.append(c1(i))
    total = 0
    for t in tasks:
        total = total + await t
    total = total + await gather_level1(1)
    return total


async def lock_worker(lock: asyncio.Lock) -> int:
    async with lock:
        t = asyncio.create_task(leaf(10))
        return await t


async def sem_worker(sem: asyncio.Semaphore) -> int:
    async with sem:
        t = asyncio.create_task(leaf(10))
        return await t


async def bsem_worker(sem: asyncio.BoundedSemaphore) -> int:
    async with sem:
        t = asyncio.create_task(leaf(10))
        return await t


async def test_sync_primitives() -> int:
    lock = asyncio.Lock()
    sem1 = asyncio.Semaphore(1)
    sem2 = asyncio.Semaphore(2)
    bsem = asyncio.BoundedSemaphore(1)
    tasks: list[Promise[int]] = []
    for _ in range(60):
        tasks.append(lock_worker(lock))
        tasks.append(sem_worker(sem1))
        tasks.append(sem_worker(sem2))
        tasks.append(bsem_worker(bsem))
    total = 0
    for t in tasks:
        total = total + await t
    return total


async def failing_child() -> int:
    raise ValueError("helped-error")


async def await_existing(task: Promise[int]) -> int:
    return await task


async def test_create_task_and_error() -> int:
    t = asyncio.create_task(leaf(41))
    val = await await_existing(t)
    bad = asyncio.create_task(failing_child())
    caught = 0
    try:
        _ = await bad
    except ValueError as err:
        if str(err) == "helped-error":
            caught = 1
    return val + caught


async def help_chain(n: int) -> int:
    if n <= 0:
        return 0
    child = help_chain(n - 1)
    return 1 + await child


async def rand_node(
    seed: int, depth: int, locks: list[asyncio.Lock], older: Promise[int]
) -> int:
    nxt = (seed * 1103515245 + 12345) & 2147483647
    if depth <= 0:
        return (nxt % 7) + 1
    res = 0
    async with locks[depth - 1]:
        a = rand_node(nxt + 1, depth - 1, locks, older)
        b = rand_node(nxt + 2, depth - 1, locks, older)
        res = (await a) + (await b)
    if (nxt % 3) == 0:
        res = res + await older
    return res


async def test_random_trees() -> int:
    locks = [asyncio.Lock(), asyncio.Lock(), asyncio.Lock()]
    base = leaf(5)
    tasks: list[Promise[int]] = []
    for seed in range(1, 25):
        tasks.append(rand_node(seed * 97, 3, locks, base))
    total = 0
    for t in tasks:
        total = total + await t
    return total


async def test_ten_thousand() -> int:
    tasks: list[Promise[int]] = []
    for i in range(10000):
        tasks.append(leaf(i))
    total = 0
    for t in tasks:
        total = total + await t
    return total


async def run_suite(ceiling: int, run_deep: bool, run_10k: bool) -> str:
    r1 = await test_foo_burst(ceiling + 1)
    r2 = await test_generators()
    r3 = await test_chains_and_nested_gather()
    r4 = await test_sync_primitives()
    r5 = await test_create_task_and_error()
    r6 = await test_random_trees()
    r7 = await help_chain(3000) if run_deep else 0
    r8 = await test_ten_thousand() if run_10k else 0
    return f"{r1},{r2},{r3},{r4},{r5},{r6},{r7},{r8}"
"""
        runner_java = """\
import java.util.concurrent.ThreadPoolExecutor;

public class SuiteRunner {
    public static void main(String[] args) throws Exception {
        int ceiling = Integer.parseInt(args[0]);
        boolean runDeep = Boolean.parseBoolean(args[1]);
        boolean run10k = Boolean.parseBoolean(args[2]);
        String out = (String) Main.run_suite(ceiling, runDeep, run10k).get();
        ThreadPoolExecutor exec = (ThreadPoolExecutor) py2apk.executor();
        int largest = exec.getLargestPoolSize();
        int current = exec.getPoolSize();
        System.out.println(out);
        System.out.println("largest=" + largest + " current=" + current);
        if (largest > ceiling) {
            throw new AssertionError("exceeded ceiling: " + largest + " > " + ceiling);
        }
        if (run10k && (current < 4 || current > 16)) {
            throw new AssertionError("bad pool size after 10k: " + current);
        }
    }
}
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            classes = _compile_and_assemble(
                root, {"Main.py": suite_src}, jasmin_jar, java_bin
            )
            runner = root / "SuiteRunner.java"
            _ = runner.write_text(runner_java, encoding="utf-8")
            compiled = subprocess.run(  # noqa: S603
                [javac_bin, "-cp", str(classes), str(runner), "-d", str(classes)],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            for ceiling, run_deep, run_10k in (
                (1, True, False),
                (2, False, False),
                (16, True, True),
            ):
                res = subprocess.run(  # noqa: S603
                    [
                        java_bin,
                        "-Xverify:all",
                        f"-Dpy2apk.pool.max={ceiling}",
                        "-cp",
                        str(classes),
                        "SuiteRunner",
                        str(ceiling),
                        str(run_deep).lower(),
                        str(run_10k).lower(),
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
                self.assertEqual(res.returncode, 0, f"ceiling={ceiling}\n{res.stderr}")
                self.assertEqual(res.stderr, "")
                lines = res.stdout.splitlines()
                parts = [int(x) for x in lines[0].split(",")]
                self.assertGreater(parts[0], 0)
                self.assertEqual(parts[1], 40 * (2 + 1 + 0 + 3))
                self.assertEqual(parts[3], 60 * 4 * 11)
                self.assertEqual(parts[4], 43)
                self.assertGreater(parts[5], 0)
                if run_deep:
                    self.assertEqual(parts[6], 3000)
                if run_10k:
                    self.assertEqual(parts[7], 10000 * 10001 // 2)


    def test_suspend_stress_ceilings_10k_and_fixed_seed_races(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, javac_bin, java_bin = tools
        suite_src = """\
import asyncio
from py2apk import Promise, resolved

async def ev_waiter(ev: asyncio.Event, idx: int, total: int) -> int:
    if idx == total - 1:
        ev.set()
        return 1
    await ev.wait()
    return 1

async def sem_waiter(sem: asyncio.Semaphore) -> int:
    await sem.acquire()
    return 1

async def lock_releaser(lk: asyncio.Lock) -> None:
    await asyncio.sleep(0.0)
    lk.release()

async def forever_sleep() -> None:
    while True:
        await asyncio.sleep(60.0)

async def short_job() -> int:
    await asyncio.sleep(0.0)
    return 123

async def sleep_waiter(i: int) -> int:
    await asyncio.sleep(0.04)
    return i

async def pausing_val(x: int) -> int:
    await asyncio.sleep(0.0)
    return x + 5

def sync_get(p: Promise[int]) -> int:
    return p.get()

async def race_child(mode: int) -> int:
    if mode == 0:
        return 10
    if mode == 1:
        await asyncio.sleep(0.0)
        return 20
    await asyncio.sleep(0.015)
    return 30

async def race_parent(mode: int) -> int:
    return await race_child(mode)

async def run_suite(run_10k: bool) -> str:
    # 1. 100 tasks wait on Event set by last task
    ev = asyncio.Event()
    ev_tasks = [asyncio.create_task(ev_waiter(ev, i, 100)) for i in range(100)]
    ev_sum = 0
    for r in await asyncio.gather(*ev_tasks):
        ev_sum += r

    # 2. 20 tasks wait on Semaphore(0), released by another task
    sem = asyncio.Semaphore(0)
    sem_tasks = [asyncio.create_task(sem_waiter(sem)) for _ in range(20)]
    async def release_20(s: asyncio.Semaphore) -> None:
        await asyncio.sleep(0.0)
        for _ in range(20):
            s.release()
    rel = asyncio.create_task(release_20(sem))
    sem_sum = 0
    for r in await asyncio.gather(*sem_tasks):
        sem_sum += r
    await rel

    # 3. Another task releases Lock
    lk = asyncio.Lock()
    await lk.acquire()
    t_lk = asyncio.create_task(lock_releaser(lk))
    await lk.acquire()
    lk.release()
    await t_lk

    # 4. Short task behind 100 infinite-sleep tasks
    sleepers = [asyncio.create_task(forever_sleep()) for _ in range(100)]
    short_res = await short_job()
    for sp in sleepers:
        sp.cancel()
    for sp in sleepers:
        try:
            await sp
        except asyncio.CancelledError:
            pass

    # 5. Normal def calling Promise.get() for a task that pauses
    got = sync_get(pausing_val(37))

    # 6. Fixed-seed race/cancel rounds (done before, during, after pause + cancel)
    seed = 12345
    race_ok = 0
    for _ in range(40):
        seed = (seed * 1103515245 + 12345) & 2147483647
        mode = seed % 3
        do_cancel = ((seed // 3) % 2) == 1
        t = asyncio.create_task(race_parent(mode))
        if do_cancel:
            if mode == 2:
                await asyncio.sleep(0.0)
            t.cancel()
        try:
            _ = await t
            race_ok += 1
        except asyncio.CancelledError:
            race_ok += 1

    # 7. 10000 waiting tasks at the same time
    ten_k = 0
    if run_10k:
        many = [asyncio.create_task(sleep_waiter(1)) for _ in range(10000)]
        for v in await asyncio.gather(*many):
            ten_k += v

    return f"{ev_sum},{sem_sum},{short_res},{got},{race_ok},{ten_k}"

def run_all(run_10k: bool) -> str:
    return asyncio.run(run_suite(run_10k))
"""
        runner_java = """\
import java.util.concurrent.ThreadPoolExecutor;

public class StressRunner {
    public static void main(String[] args) {
        int ceiling = Integer.parseInt(args[0]);
        boolean run10k = Boolean.parseBoolean(args[1]);
        String out = Main.run_all(run10k);
        ThreadPoolExecutor exec = (ThreadPoolExecutor) py2apk.executor();
        int largest = exec.getLargestPoolSize();
        System.out.println(out);
        System.out.println("largest=" + largest);
        if (largest > ceiling) {
            throw new AssertionError("exceeded ceiling: " + largest + " > " + ceiling);
        }
    }
}
"""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            classes = _compile_and_assemble(
                root, {"Main.py": suite_src}, jasmin_jar, java_bin
            )
            runner = root / "StressRunner.java"
            _ = runner.write_text(runner_java, encoding="utf-8")
            compiled = subprocess.run(  # noqa: S603
                [javac_bin, "-cp", str(classes), str(runner), "-d", str(classes)],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            for ceiling, run_10k in ((1, True), (2, False), (16, True)):
                res = subprocess.run(  # noqa: S603
                    [
                        java_bin,
                        "-Xverify:all",
                        f"-Dpy2apk.pool.max={ceiling}",
                        "-cp",
                        str(classes),
                        "StressRunner",
                        str(ceiling),
                        str(run_10k).lower(),
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(res.returncode, 0, f"ceiling={ceiling}\n{res.stderr}")
                self.assertEqual(res.stderr, "")
                lines = res.stdout.splitlines()
                expected_10k = 10000 if run_10k else 0
                self.assertEqual(
                    lines[0], f"100,20,123,42,40,{expected_10k}"
                )

    def test_blocking_get_resumes_a_paused_task_one_time(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, _javac_bin, java_bin = tools
        source = """\
import asyncio
from py2apk import Promise


async def one() -> int:
    await asyncio.sleep(0.001)
    return 1


async def child() -> int:
    total = 0
    for _ in range(6):
        total += await one()
    return total


async def waiter(a: asyncio.Event, b: asyncio.Event) -> None:
    await a.wait()
    await b.wait()


async def setter(a: asyncio.Event, b: asyncio.Event) -> int:
    a.set()
    b.set()
    return 2


async def wait_event(a: asyncio.Event) -> int:
    await a.wait()
    return 3


async def set_event(a: asyncio.Event) -> None:
    await asyncio.sleep(0)
    a.set()


def block(p: Promise[int]) -> int:
    return p.get()


async def go() -> None:
    a = asyncio.Event()
    b = asyncio.Event()
    w = asyncio.create_task(waiter(a, b))
    await asyncio.sleep(0.05)
    print(block(asyncio.create_task(setter(a, b))))
    await w
    c = asyncio.Event()
    t = asyncio.create_task(wait_event(c))
    s = asyncio.create_task(set_event(c))
    print(block(t))
    await s
    bad = 0
    for _ in range(300):
        t = asyncio.create_task(child())
        await asyncio.sleep(0.002)
        if block(t) != 6:
            bad += 1
    print("bad", bad)


def main(args: list[str]) -> None:
    asyncio.run(go())
"""
        with tempfile.TemporaryDirectory() as temporary:
            classes = _compile_and_assemble(
                Path(temporary), {"Main.py": source}, jasmin_jar, java_bin
            )
            for ceiling in (1, 2, 16):
                with self.subTest(ceiling=ceiling):
                    result = _run_verified_class(
                        java_bin,
                        classes,
                        "Main",
                        jvm_args=(f"-Dpy2apk.pool.max={ceiling}",),
                    )
                    self.assertEqual(result.stderr, "")
                    self.assertEqual(result.stdout.splitlines(), ["2", "3", "bad 0"])


if __name__ == "__main__":
    unittest.main()
