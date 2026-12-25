"""Tasks, sleep, locks, and network streams.

The ``py2apk`` pool starts 4 ready daemon threads, grows to a hard ceiling of
16, and queues extra tasks. Up to 16 requests can be open at one time.
``await`` on a known ``async def`` runs on the same pool thread. On the UI
thread, start an ``async def`` without waiting and update views with
``runOnUiThread``; calling ``asyncio.run`` there raises ``RuntimeError``.
There is no event loop. See ``docs/asyncio-threads.md`` for why.
"""

from __future__ import annotations

from collections.abc import Callable
from ssl import SSLContext
from typing import cast

from java.io import BufferedInputStream, ByteArrayOutputStream, OutputStream
from java.lang import Object, Runnable, Throwable
from java.net import InetSocketAddress, Socket
from java.net import SocketTimeoutException as TimeoutError  # noqa: A004
from java.util.concurrent import Semaphore as JavaSemaphore
from py2apk import (
    CancelledError,
    ExceptionGroup,
    InvalidStateError,  # noqa: F401
    Promise,
    caller_task,
    cancel_delay,
    in_blocking_mode,
    schedule_delay,
    submit,
    submit_io,
)
from py2apk import Promise as Task  # noqa: F401


class QueueEmpty(Exception):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class QueueFull(Exception):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class IncompleteReadError(EOFError):
    partial: bytes
    expected: int | None

    def __init__(self, partial: bytes, expected: int | None) -> None:
        super().__init__("incomplete read")
        self.partial = partial
        self.expected = expected


class _CompleteSleep(Runnable):
    target: Promise
    result: Object

    def __init__(self, target: Promise, result: Object) -> None:
        self.target = target
        self.result = result

    def run(self) -> None:
        self.target.complete(self.result)


class _CancelSleep(Runnable):
    handle: Object

    def __init__(self, handle: Object) -> None:
        self.handle = handle

    def run(self) -> None:
        cancel_delay(self.handle)


async def sleep(delay: float, result: Object | None = None) -> Object:
    target: Promise[Object] = Promise()  # ty: ignore[invalid-type-form]
    task = _CompleteSleep(target, result)
    if delay <= 0.0:
        if in_blocking_mode():
            target.complete(result)
        else:
            submit(task)
    else:
        ms = int(delay * 1000.0)
        if ms <= 0:
            ms = 1
        handle = schedule_delay(ms, task)
        target.set_cancel_hook(_CancelSleep(handle))
    return await target  # ty: ignore[invalid-await]


class Semaphore:
    guard: JavaSemaphore
    count: int
    waiters: list[Promise[bool]]  # ty: ignore[invalid-type-form]

    def __init__(self, value: int = 1) -> None:
        if value < 0:
            raise ValueError("Semaphore initial value must be >= 0")
        self.guard = JavaSemaphore(1)
        self.count = value
        self.waiters = []

    async def acquire(self) -> bool:
        self.guard.acquireUninterruptibly()
        if self.count > 0 and len(self.waiters) == 0:
            self.count = self.count - 1
            self.guard.release()
            return True
        waiter: Promise[bool] = Promise()  # ty: ignore[invalid-type-form]
        self.waiters.append(waiter)
        self.guard.release()
        return await waiter  # ty: ignore[invalid-await]

    def release(self) -> None:
        woke = cast(Promise, None)
        self.guard.acquireUninterruptibly()
        try:
            while len(self.waiters) > 0:
                candidate = self.waiters.pop(0)
                if candidate.try_claim_value(True):
                    woke = candidate
                    break
            if woke is None:
                self.count = self.count + 1
        finally:
            self.guard.release()
        if woke is not None:
            woke.finish_publish()

    def locked(self) -> bool:
        self.guard.acquireUninterruptibly()
        try:
            return self.count == 0
        finally:
            self.guard.release()

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> None:
        self.release()


class BoundedSemaphore:
    guard: JavaSemaphore
    count: int
    bound: int
    waiters: list[Promise[bool]]  # ty: ignore[invalid-type-form]

    def __init__(self, value: int = 1) -> None:
        if value < 0:
            raise ValueError("BoundedSemaphore initial value must be >= 0")
        self.guard = JavaSemaphore(1)
        self.count = value
        self.bound = value
        self.waiters = []

    async def acquire(self) -> bool:
        self.guard.acquireUninterruptibly()
        if self.count > 0 and len(self.waiters) == 0:
            self.count = self.count - 1
            self.guard.release()
            return True
        waiter: Promise[bool] = Promise()  # ty: ignore[invalid-type-form]
        self.waiters.append(waiter)
        self.guard.release()
        return await waiter  # ty: ignore[invalid-await]

    def release(self) -> None:
        woke = cast(Promise, None)
        self.guard.acquireUninterruptibly()
        try:
            while len(self.waiters) > 0:
                candidate = self.waiters.pop(0)
                if candidate.try_claim_value(True):
                    woke = candidate
                    break
            if woke is None:
                if self.count >= self.bound:
                    raise ValueError("Semaphore released too many times")
                self.count = self.count + 1
        finally:
            self.guard.release()
        if woke is not None:
            woke.finish_publish()

    def locked(self) -> bool:
        self.guard.acquireUninterruptibly()
        try:
            return self.count == 0
        finally:
            self.guard.release()

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> None:
        self.release()


class Lock:
    guard: JavaSemaphore
    held: bool
    waiters: list[Promise[bool]]  # ty: ignore[invalid-type-form]

    def __init__(self) -> None:
        self.guard = JavaSemaphore(1)
        self.held = False
        self.waiters = []

    async def acquire(self) -> bool:
        self.guard.acquireUninterruptibly()
        if not self.held and len(self.waiters) == 0:
            self.held = True
            self.guard.release()
            return True
        waiter: Promise[bool] = Promise()  # ty: ignore[invalid-type-form]
        self.waiters.append(waiter)
        self.guard.release()
        return await waiter  # ty: ignore[invalid-await]

    def release(self) -> None:
        woke = cast(Promise, None)
        self.guard.acquireUninterruptibly()
        try:
            if not self.held:
                raise RuntimeError("Lock is not acquired.")
            while len(self.waiters) > 0:
                candidate = self.waiters.pop(0)
                if candidate.try_claim_value(True):
                    woke = candidate
                    break
            if woke is None:
                self.held = False
        finally:
            self.guard.release()
        if woke is not None:
            woke.finish_publish()

    def locked(self) -> bool:
        self.guard.acquireUninterruptibly()
        try:
            return self.held
        finally:
            self.guard.release()

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> None:
        self.release()


class Event:
    guard: JavaSemaphore
    flag: bool
    waiters: list[Promise[bool]]  # ty: ignore[invalid-type-form]

    def __init__(self) -> None:
        self.guard = JavaSemaphore(1)
        self.flag = False
        self.waiters = []

    def is_set(self) -> bool:
        self.guard.acquireUninterruptibly()
        try:
            return self.flag
        finally:
            self.guard.release()

    def set(self) -> None:
        woken: list[Promise] = []
        self.guard.acquireUninterruptibly()
        try:
            self.flag = True
            while len(self.waiters) > 0:
                candidate = self.waiters.pop(0)
                if candidate.try_claim_value(True):
                    woken.append(candidate)
        finally:
            self.guard.release()
        i = 0
        while i < len(woken):
            woken[i].finish_publish()
            i = i + 1

    def clear(self) -> None:
        self.guard.acquireUninterruptibly()
        try:
            self.flag = False
        finally:
            self.guard.release()

    async def wait(self) -> bool:
        self.guard.acquireUninterruptibly()
        if self.flag:
            self.guard.release()
            return True
        waiter: Promise[bool] = Promise()  # ty: ignore[invalid-type-form]
        self.waiters.append(waiter)
        self.guard.release()
        return await waiter  # ty: ignore[invalid-await]


class Condition:
    lock: Lock
    guard: JavaSemaphore
    waiters: list[Promise[bool]]  # ty: ignore[invalid-type-form]

    def __init__(self, lock: Lock | None = None) -> None:
        self.lock = lock if lock is not None else Lock()
        self.guard = JavaSemaphore(1)
        self.waiters = []

    async def acquire(self) -> bool:
        return await self.lock.acquire()

    def release(self) -> None:
        self.lock.release()

    def locked(self) -> bool:
        return self.lock.locked()

    async def __aenter__(self) -> None:
        await self.acquire()

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> None:
        self.release()

    async def wait(self) -> bool:
        if not self.lock.locked():
            raise RuntimeError("cannot wait on un-acquired lock")
        waiter: Promise[bool] = Promise()  # ty: ignore[invalid-type-form]
        self.guard.acquireUninterruptibly()
        try:
            self.waiters.append(waiter)
        finally:
            self.guard.release()
        self.lock.release()
        try:
            await waiter  # ty: ignore[invalid-await]
        finally:
            await self.lock.acquire()
        return True

    def notify(self, n: int = 1) -> None:
        if not self.lock.locked():
            raise RuntimeError("cannot notify on un-acquired lock")
        woken: list[Promise] = []
        self.guard.acquireUninterruptibly()
        try:
            while len(woken) < n and len(self.waiters) > 0:
                candidate = self.waiters.pop(0)
                if candidate.try_claim_value(True):
                    woken.append(candidate)
        finally:
            self.guard.release()
        i = 0
        while i < len(woken):
            woken[i].finish_publish()
            i = i + 1

    def notify_all(self) -> None:
        if not self.lock.locked():
            raise RuntimeError("cannot notify on un-acquired lock")
        woken: list[Promise] = []
        self.guard.acquireUninterruptibly()
        try:
            while len(self.waiters) > 0:
                candidate = self.waiters.pop(0)
                if candidate.try_claim_value(True):
                    woken.append(candidate)
        finally:
            self.guard.release()
        i = 0
        while i < len(woken):
            woken[i].finish_publish()
            i = i + 1


class Queue:
    maxsize: int
    guard: JavaSemaphore
    items: list[Object]
    getters: list[Promise[Object]]  # ty: ignore[invalid-type-form]
    putters: list[Promise[bool]]  # ty: ignore[invalid-type-form]
    putter_items: list[Object]
    unfinished: int
    finished: Event

    def __init__(self, maxsize: int = 0) -> None:
        self.maxsize = maxsize
        self.guard = JavaSemaphore(1)
        self.items = []
        self.getters = []
        self.putters = []
        self.putter_items = []
        self.unfinished = 0
        self.finished = Event()
        self.finished.set()

    def qsize(self) -> int:
        self.guard.acquireUninterruptibly()
        try:
            return len(self.items)
        finally:
            self.guard.release()

    def empty(self) -> bool:
        return self.qsize() == 0

    def full(self) -> bool:
        if self.maxsize <= 0:
            return False
        return self.qsize() >= self.maxsize

    def put_nowait(self, item: Object) -> None:
        woke = cast(Promise, None)
        self.guard.acquireUninterruptibly()
        try:
            while len(self.getters) > 0:
                candidate = self.getters.pop(0)
                if candidate.try_claim_value(item):
                    woke = candidate
                    break
            if woke is None:
                if self.maxsize > 0 and len(self.items) >= self.maxsize:
                    raise QueueFull()
                self.items.append(item)
            self.unfinished = self.unfinished + 1
            self.finished.clear()
        finally:
            self.guard.release()
        if woke is not None:
            woke.finish_publish()

    async def put(self, item: Object) -> None:
        woke = cast(Promise, None)
        putter = cast(Promise, None)
        self.guard.acquireUninterruptibly()
        try:
            while len(self.getters) > 0:
                candidate = self.getters.pop(0)
                if candidate.try_claim_value(item):
                    woke = candidate
                    break
            if woke is not None:
                self.unfinished = self.unfinished + 1
                self.finished.clear()
            elif self.maxsize <= 0 or len(self.items) < self.maxsize:
                self.items.append(item)
                self.unfinished = self.unfinished + 1
                self.finished.clear()
            else:
                putter = Promise()
                self.putters.append(putter)
                self.putter_items.append(item)
        finally:
            self.guard.release()
        if woke is not None:
            woke.finish_publish()
            return
        if putter is not None:
            wait_put: Promise[bool] = putter  # ty: ignore[invalid-type-form]
            await wait_put  # ty: ignore[invalid-await]

    def get_nowait(self) -> Object:
        woke = cast(Promise, None)
        item = cast(Object, None)
        self.guard.acquireUninterruptibly()
        try:
            if len(self.items) == 0:
                raise QueueEmpty()
            item = self.items.pop(0)
            while len(self.putters) > 0:
                cand = self.putters.pop(0)
                p_item = self.putter_items.pop(0)
                if cand.try_claim_value(True):
                    self.items.append(p_item)
                    self.unfinished = self.unfinished + 1
                    self.finished.clear()
                    woke = cand
                    break
        finally:
            self.guard.release()
        if woke is not None:
            woke.finish_publish()
        return item

    async def get(self) -> Object:
        woke = cast(Promise, None)
        getter = cast(Promise, None)
        item = cast(Object, None)
        self.guard.acquireUninterruptibly()
        try:
            if len(self.items) > 0:
                item = self.items.pop(0)
                while len(self.putters) > 0:
                    cand = self.putters.pop(0)
                    p_item = self.putter_items.pop(0)
                    if cand.try_claim_value(True):
                        self.items.append(p_item)
                        self.unfinished = self.unfinished + 1
                        self.finished.clear()
                        woke = cand
                        break
            else:
                getter = Promise()
                self.getters.append(getter)
        finally:
            self.guard.release()
        if woke is not None:
            woke.finish_publish()
        if getter is not None:
            wait_get: Promise[Object] = getter  # ty: ignore[invalid-type-form]
            return await wait_get  # ty: ignore[invalid-await]
        return item

    def task_done(self) -> None:
        self.guard.acquireUninterruptibly()
        try:
            if self.unfinished <= 0:
                raise ValueError("task_done() called too many times")
            self.unfinished = self.unfinished - 1
            if self.unfinished == 0:
                self.finished.set()
        finally:
            self.guard.release()

    async def join(self) -> None:
        await self.finished.wait()


class _ForwardPromise(Runnable):
    source: Promise
    target: Promise

    def __init__(self, source: Promise, target: Promise) -> None:
        self.source = source
        self.target = target

    def run(self) -> None:
        if self.source.error is not None:
            self.target.try_fail(self.source.error)
        else:
            self.target.try_complete(self.source.value)


def shield(awaitable: Promise) -> Promise:
    outer = Promise()
    fwd = _ForwardPromise(awaitable, outer)
    if not awaitable.then(fwd):
        fwd.run()
    return outer


class _WaitForTimeout(Runnable):
    result: Promise
    inner: Promise

    def __init__(self, result: Promise, inner: Promise) -> None:
        self.result = result
        self.inner = inner

    def run(self) -> None:
        if self.result.try_fail(cast(Throwable, TimeoutError("timed out"))):
            self.inner.cancel()


class _WaitForCancel(Runnable):
    timer: Object
    inner: Promise

    def __init__(self, timer: Object, inner: Promise) -> None:
        self.timer = timer
        self.inner = inner

    def run(self) -> None:
        cancel_delay(self.timer)
        self.inner.cancel()


class _WaitForDone(Runnable):
    inner: Promise
    result: Promise
    timer: Object

    def __init__(self, inner: Promise, result: Promise, timer: Object) -> None:
        self.inner = inner
        self.result = result
        self.timer = timer

    def run(self) -> None:
        cancel_delay(self.timer)
        if self.inner.error is not None:
            self.result.try_fail(self.inner.error)
        else:
            self.result.try_complete(self.inner.value)


def wait_for(awaitable: Promise, timeout_s: float | None) -> Promise:
    if timeout_s is None:
        return awaitable
    result = Promise()
    if timeout_s <= 0.0:
        if awaitable.is_done():
            fwd = _ForwardPromise(awaitable, result)
            fwd.run()
        else:
            awaitable.cancel()
            result.try_fail(cast(Throwable, TimeoutError("timed out")))
        return result
    ms = int(timeout_s * 1000.0)
    if ms <= 0:
        ms = 1
    timer = schedule_delay(ms, _WaitForTimeout(result, awaitable))
    result.set_cancel_hook(_WaitForCancel(timer, awaitable))
    done = _WaitForDone(awaitable, result, timer)
    if not awaitable.then(done):
        done.run()
    return result


class _TimeoutFire(Runnable):
    owner: _Timeout

    def __init__(self, owner: _Timeout) -> None:
        self.owner = owner

    def run(self) -> None:
        self.owner._fire()


class _Timeout:
    delay: float | None
    task: Promise
    handle: Object
    expired: bool
    exited: bool
    guard: JavaSemaphore

    def __init__(self, delay: float | None) -> None:
        self.delay = delay
        self.task = cast(Promise, None)
        self.handle = cast(Object, None)
        self.expired = False
        self.exited = False
        self.guard = JavaSemaphore(1)

    def _fire(self) -> None:
        target = cast(Promise, None)
        self.guard.acquireUninterruptibly()
        try:
            if not self.exited:
                self.expired = True
                target = self.task
        finally:
            self.guard.release()
        if target is not None:
            target.cancel()

    async def __aenter__(self) -> _Timeout:
        self.task = caller_task()
        if self.delay is not None and self.task is not None:
            if self.delay <= 0.0:
                self._fire()
            else:
                ms = int(self.delay * 1000.0)
                if ms <= 0:
                    ms = 1
                self.handle = schedule_delay(ms, _TimeoutFire(self))
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool:
        was_expired = False
        self.guard.acquireUninterruptibly()
        try:
            self.exited = True
            was_expired = self.expired
        finally:
            self.guard.release()
        cancel_delay(self.handle)
        if was_expired and isinstance(exc_value, CancelledError):
            raise TimeoutError("timed out")
        return False


def timeout(delay: float | None) -> _Timeout:
    return _Timeout(delay)


class _TaskGroupWatcher(Runnable):
    group: TaskGroup
    task: Promise

    def __init__(self, group: TaskGroup, task: Promise) -> None:
        self.group = group
        self.task = task

    def run(self) -> None:
        self.group._on_task_done(self.task)


class TaskGroup:
    guard: JavaSemaphore
    tasks: list[Promise]
    errors: list[Throwable]
    parent: Promise
    aborting: bool

    def __init__(self) -> None:
        self.guard = JavaSemaphore(1)
        self.tasks = []
        self.errors = []
        self.parent = cast(Promise, None)
        self.aborting = False

    def create_task(self, coro: Promise) -> Promise:
        cancel_now = False
        self.guard.acquireUninterruptibly()
        try:
            self.tasks.append(coro)
            if self.aborting:
                cancel_now = True
        finally:
            self.guard.release()
        watcher = _TaskGroupWatcher(self, coro)
        if not coro.then(watcher):
            watcher.run()
        if cancel_now:
            coro.cancel()
        return coro

    def _on_task_done(self, task: Promise) -> None:
        err = task.error
        if err is None or isinstance(err, CancelledError):
            return
        to_cancel: list[Promise] = []
        parent = cast(Promise, None)
        self.guard.acquireUninterruptibly()
        try:
            self.errors.append(err)
            if not self.aborting:
                self.aborting = True
                parent = self.parent
                i = 0
                while i < len(self.tasks):
                    other = self.tasks[i]
                    if other is not task:
                        to_cancel.append(other)
                    i = i + 1
        finally:
            self.guard.release()
        i = 0
        while i < len(to_cancel):
            to_cancel[i].cancel()
            i = i + 1
        if parent is not None:
            parent.cancel()

    def _cancel_all(self) -> None:
        to_cancel: list[Promise] = []
        self.guard.acquireUninterruptibly()
        try:
            self.aborting = True
            i = 0
            while i < len(self.tasks):
                to_cancel.append(self.tasks[i])
                i = i + 1
        finally:
            self.guard.release()
        i = 0
        while i < len(to_cancel):
            to_cancel[i].cancel()
            i = i + 1

    async def __aenter__(self) -> TaskGroup:
        self.parent = caller_task()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool:
        propagate_cancel = False
        self.guard.acquireUninterruptibly()
        try:
            self.parent = cast(Promise, None)
            if exc_value is not None:
                if isinstance(exc_value, CancelledError):
                    if not self.aborting:
                        propagate_cancel = True
                else:
                    self.errors.append(cast(Throwable, exc_value))
        finally:
            self.guard.release()
        if exc_value is not None:
            self._cancel_all()
        idx = 0
        while True:
            self.guard.acquireUninterruptibly()
            next_task = cast(Promise, None)
            try:
                if idx < len(self.tasks):
                    next_task = self.tasks[idx]
                    idx = idx + 1
            finally:
                self.guard.release()
            if next_task is None:
                break
            try:
                await_item: Promise[Object] = next_task  # ty: ignore[invalid-type-form]
                await await_item  # ty: ignore[invalid-await]
            except Throwable:
                pass
        if propagate_cancel:
            return False
        if len(self.errors) > 0:
            raise ExceptionGroup("unhandled errors in a TaskGroup", list(self.errors))
        return exc_value is not None and isinstance(exc_value, CancelledError)


class _ToThreadTask(Runnable):
    fn: Callable[[], Object]
    target: Promise

    def __init__(self, fn: Callable[[], Object], target: Promise) -> None:
        self.fn = fn
        self.target = target

    def run(self) -> None:
        try:
            self.target.try_complete(self.fn())
        except Throwable as exc:
            self.target.try_fail(exc)


def _to_thread(fn: Callable[[], Object]) -> Promise:
    target = Promise()
    submit_io(_ToThreadTask(fn, target))
    return target


class _CloseSocket(Runnable):
    raw: Socket

    def __init__(self, raw: Socket) -> None:
        self.raw = raw

    def run(self) -> None:
        try:  # noqa: SIM105
            self.raw.close()
        except Throwable:
            pass


class _ReadTask(Runnable):
    stream: BufferedInputStream
    n: int
    target: Promise

    def __init__(self, stream: BufferedInputStream, n: int, target: Promise) -> None:
        self.stream = stream
        self.n = n
        self.target = target

    def run(self) -> None:
        try:
            out = ByteArrayOutputStream()
            while out.size() != self.n:
                octet = self.stream.read()
                if octet < 0:
                    break
                out.write(octet)
                if self.n > 0 and self.stream.available() == 0:
                    break
            self.target.try_complete(out.toByteArray())
        except Throwable as exc:
            self.target.try_fail(exc)


class _ReadlineTask(Runnable):
    stream: BufferedInputStream
    target: Promise

    def __init__(self, stream: BufferedInputStream, target: Promise) -> None:
        self.stream = stream
        self.target = target

    def run(self) -> None:
        try:
            out = ByteArrayOutputStream()
            octet = 0
            while octet != 10:
                octet = self.stream.read()
                if octet < 0:
                    break
                out.write(octet)
            self.target.try_complete(out.toByteArray())
        except Throwable as exc:
            self.target.try_fail(exc)


class _ReadExactlyTask(Runnable):
    stream: BufferedInputStream
    n: int
    target: Promise

    def __init__(self, stream: BufferedInputStream, n: int, target: Promise) -> None:
        self.stream = stream
        self.n = n
        self.target = target

    def run(self) -> None:
        try:
            if self.n < 0:
                raise ValueError("readexactly size can not be less than zero")
            out = ByteArrayOutputStream()
            while out.size() < self.n:
                octet = self.stream.read()
                if octet < 0:
                    raise IncompleteReadError(out.toByteArray(), self.n)
                out.write(octet)
            self.target.try_complete(out.toByteArray())
        except Throwable as exc:
            self.target.try_fail(exc)


def _ends_with_bytes(data: bytes, sep: bytes) -> bool:
    slen = len(sep)
    dlen = len(data)
    if dlen < slen:
        return False
    i = 0
    off = dlen - slen
    while i < slen:
        if data[off + i] != sep[i]:
            return False
        i = i + 1
    return True


class _ReadUntilTask(Runnable):
    stream: BufferedInputStream
    sep: bytes
    target: Promise

    def __init__(
        self, stream: BufferedInputStream, sep: bytes, target: Promise
    ) -> None:
        self.stream = stream
        self.sep = sep
        self.target = target

    def run(self) -> None:
        try:
            if len(self.sep) == 0:
                raise ValueError("Separator should be at least one-byte string")
            out = ByteArrayOutputStream()
            while True:
                octet = self.stream.read()
                if octet < 0:
                    raise IncompleteReadError(out.toByteArray(), None)
                out.write(octet)
                if out.size() >= len(self.sep):
                    cur = out.toByteArray()
                    if _ends_with_bytes(cur, self.sep):
                        self.target.try_complete(cur)
                        return
        except Throwable as exc:
            self.target.try_fail(exc)


class StreamReader:
    raw: Socket
    stream: BufferedInputStream

    def __init__(self, stream: BufferedInputStream, raw: Socket | None = None) -> None:
        self.stream = stream
        self.raw = cast(Socket, raw)

    async def read(self, n: int = -1) -> bytes:
        """Read all until the end, or wait for 1 to ``n`` bytes."""
        target: Promise[bytes] = Promise()  # ty: ignore[invalid-type-form]
        if self.raw is not None:
            target.set_cancel_hook(_CloseSocket(self.raw))
        submit_io(_ReadTask(self.stream, n, target))
        return await target  # ty: ignore[invalid-await]

    async def readline(self) -> bytes:
        target: Promise[bytes] = Promise()  # ty: ignore[invalid-type-form]
        if self.raw is not None:
            target.set_cancel_hook(_CloseSocket(self.raw))
        submit_io(_ReadlineTask(self.stream, target))
        return await target  # ty: ignore[invalid-await]

    async def readexactly(self, n: int) -> bytes:
        target: Promise[bytes] = Promise()  # ty: ignore[invalid-type-form]
        if self.raw is not None:
            target.set_cancel_hook(_CloseSocket(self.raw))
        submit_io(_ReadExactlyTask(self.stream, n, target))
        return await target  # ty: ignore[invalid-await]

    async def readuntil(self, separator: bytes | None = None) -> bytes:
        sep = b"\n" if separator is None else separator
        target: Promise[bytes] = Promise()  # ty: ignore[invalid-type-form]
        if self.raw is not None:
            target.set_cancel_hook(_CloseSocket(self.raw))
        submit_io(_ReadUntilTask(self.stream, sep, target))
        return await target  # ty: ignore[invalid-await]


class _WriteTask(Runnable):
    stream: OutputStream
    data: bytes
    target: Promise

    def __init__(self, stream: OutputStream, data: bytes, target: Promise) -> None:
        self.stream = stream
        self.data = data
        self.target = target

    def run(self) -> None:
        try:
            self.stream.write(self.data, 0, len(self.data))
            self.stream.flush()
            self.target.try_complete(cast(Object, None))
        except Throwable as exc:
            self.target.try_fail(exc)


class _CloseWriterTask(Runnable):
    raw: Socket
    stream: OutputStream
    data: bytes
    target: Promise

    def __init__(
        self, raw: Socket, stream: OutputStream, data: bytes, target: Promise
    ) -> None:
        self.raw = raw
        self.stream = stream
        self.data = data
        self.target = target

    def run(self) -> None:
        try:
            try:
                if len(self.data) > 0:
                    self.stream.write(self.data, 0, len(self.data))
                    self.stream.flush()
            finally:
                self.raw.close()
            self.target.try_complete(cast(Object, None))
        except Throwable as exc:
            self.target.try_fail(exc)


class StreamWriter:
    raw: Socket
    stream: OutputStream
    waiting: ByteArrayOutputStream
    closing: Promise[None] | None  # ty: ignore[invalid-type-form]

    def __init__(self, raw: Socket) -> None:
        self.raw = raw
        self.stream = raw.getOutputStream()
        self.waiting = ByteArrayOutputStream()
        self.closing = None

    def write(self, data: bytes) -> None:
        """Keep ``data`` until ``drain`` sends it."""
        self.waiting.write(data, 0, len(data))

    async def drain(self) -> None:
        data = self.waiting.toByteArray()
        self.waiting.reset()
        target: Promise[None] = Promise()  # ty: ignore[invalid-type-form]
        target.set_cancel_hook(_CloseSocket(self.raw))
        submit_io(_WriteTask(self.stream, data, target))
        await target  # ty: ignore[invalid-await]

    def is_closing(self) -> bool:
        return self.closing is not None

    def close(self) -> None:
        """Send what is left, then close the socket, on the I/O pool."""
        if self.closing is None:
            data = self.waiting.toByteArray()
            self.waiting.reset()
            target: Promise[None] = Promise()  # ty: ignore[invalid-type-form]
            self.closing = target
            submit_io(_CloseWriterTask(self.raw, self.stream, data, target))

    async def wait_closed(self) -> None:
        if self.closing is not None:
            await self.closing


class _ConnectTask(Runnable):
    raw: Socket
    host: str
    port: int
    ssl: SSLContext | None
    target: Promise

    def __init__(
        self,
        raw: Socket,
        host: str,
        port: int,
        ssl: SSLContext | None,
        target: Promise,
    ) -> None:
        self.raw = raw
        self.host = host
        self.port = port
        self.ssl = ssl
        self.target = target

    def run(self) -> None:
        sock = self.raw
        try:
            sock.connect(InetSocketAddress(self.host, self.port))
            if self.ssl is not None:
                sock = self.ssl.secured(sock, self.host, self.port)  # ty: ignore[missing-attribute]
            reader = StreamReader(BufferedInputStream(sock.getInputStream()), sock)
            self.target.try_complete((reader, StreamWriter(sock)))
        except Throwable as exc:
            try:  # noqa: SIM105
                sock.close()
            except Throwable:
                pass
            self.target.try_fail(exc)


async def open_connection(
    host: str, port: int, ssl: SSLContext | None = None
) -> tuple[StreamReader, StreamWriter]:
    raw = Socket()
    target: Promise[tuple[StreamReader, StreamWriter]] = Promise()  # ty: ignore[invalid-type-form]
    target.set_cancel_hook(_CloseSocket(raw))
    submit_io(_ConnectTask(raw, host, port, ssl, target))
    return await target  # ty: ignore[invalid-await]
