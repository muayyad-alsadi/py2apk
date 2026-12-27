"""Tasks, sleep, locks, and non-blocking NIO network streams.

The ``py2apk`` pool starts 4 ready daemon threads, grows to a hard ceiling of
16, and queues extra tasks. A task that waits at ``await`` keeps no thread of
this pool. Network sockets share one daemon ``asyncio-select`` thread over
``java.nio.channels.Selector``; DNS lookups and ``to_thread`` run on the I/O
pool (DNS capped at 4 concurrent lookups). On the UI thread, start an
``async def`` without waiting and update views with ``runOnUiThread``; calling
``asyncio.run`` there raises ``RuntimeError``. There is no event loop. See
``docs/asyncio-threads.md`` for why.
"""

from __future__ import annotations

from collections.abc import Callable
from ssl import SSLContext, create_default_context
from typing import cast

from java.io import ByteArrayOutputStream, EOFException, IOException
from java.lang import (
    LinkageError,
    Object,
    Runnable,
    System,
    Thread,
    Throwable,
    UnsupportedOperationException,
)
from java.net import InetAddress, InetSocketAddress
from java.net import SocketTimeoutException as TimeoutError  # noqa: A004
from java.nio import ByteBuffer
from java.nio.channels import SelectionKey, Selector, SocketChannel
from java.util import ArrayList, HashMap
from java.util.concurrent import ConcurrentLinkedQueue
from java.util.concurrent import Semaphore as JavaSemaphore
from java.util.concurrent.atomic import AtomicBoolean
from javax.net.ssl import HttpsURLConnection, SSLEngine, SSLHandshakeException
from py2apk import (
    CancelledError,
    ExceptionGroup,
    InvalidStateError,  # noqa: F401
    Promise,
    caller_task,
    cancel_all,
    cancel_delay,
    schedule_delay,
    slot_get,
    slot_lock,
    slot_set,
    submit,
    submit_io,
)
from py2apk import Promise as Task  # noqa: F401

# The longest text that ``readline`` and ``readuntil`` give, as in CPython.
_LIMIT: int = 65536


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


class LimitOverrunError(Exception):
    consumed: int

    def __init__(self, message: str, consumed: int) -> None:
        super().__init__(message)
        self.consumed = consumed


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
        submit(task)
    else:
        ms = int(delay * 1000.0)
        if ms <= 0:
            ms = 1
        handle = schedule_delay(ms, task)
        target.set_cancel_hook(_CancelSleep(handle))
    return await target  # ty: ignore[invalid-await]


def _last_index(items: ArrayList, wanted: Object) -> int:
    """Return the last place of the same object as ``wanted``, or -1."""
    index = items.size() - 1
    while index >= 0 and items.get(index) is not wanted:
        index = index - 1
    return index


def _was_granted(guard: JavaSemaphore, waiters: ArrayList, waiter: Promise) -> bool:
    """Take a cancelled ``waiter`` out of the line.

    Return True when it already has its permit. Then the caller must pass the
    permit on. ``release`` gives a permit only while it holds ``guard``, and a
    waiter gets a value or an error, never both.
    """
    guard.acquireUninterruptibly()
    try:
        at = _last_index(waiters, waiter)
        if at >= 0:
            waiters.remove(at)
            return False
        return waiter.error is None
    finally:
        guard.release()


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
        try:
            return await waiter  # ty: ignore[invalid-await]
        except CancelledError:
            if _was_granted(self.guard, cast(ArrayList, self.waiters), waiter):
                self.release()
            raise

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
        try:
            return await waiter  # ty: ignore[invalid-await]
        except CancelledError:
            if _was_granted(self.guard, cast(ArrayList, self.waiters), waiter):
                self.release()
            raise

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

    def _take(self) -> Promise:
        """Take the lock and return None, or join the line and return the waiter."""
        waiter = cast(Promise, None)
        self.guard.acquireUninterruptibly()
        try:
            if not self.held and len(self.waiters) == 0:
                self.held = True
            else:
                waiter = Promise()
                self.waiters.append(waiter)
        finally:
            self.guard.release()
        return waiter

    async def acquire(self) -> bool:
        waiter = self._take()
        if waiter is None:
            return True
        turn: Promise[bool] = waiter  # ty: ignore[invalid-type-form]
        try:
            return await turn  # ty: ignore[invalid-await]
        except CancelledError:
            if _was_granted(self.guard, cast(ArrayList, self.waiters), waiter):
                self.release()
            raise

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
        held = cast(Throwable, None)
        try:
            await waiter  # ty: ignore[invalid-await]
        except CancelledError as exc:
            held = cast(Throwable, exc)
        # A cancel must not leave this method without the lock.
        while True:
            queued = self.lock._take()
            if queued is None:
                break
            turn: Promise[bool] = queued  # ty: ignore[invalid-type-form]
            try:
                await turn  # ty: ignore[invalid-await]
                break
            except CancelledError as exc:
                held = cast(Throwable, exc)
                if _was_granted(self.lock.guard, cast(ArrayList, self.lock.waiters), queued):
                    break
        if held is None:
            return True
        if _was_granted(self.guard, cast(ArrayList, self.waiters), waiter):
            self.notify()
        raise held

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

    def _give(self, item: Object) -> Promise:
        """Give ``item`` to the first live getter. Return it, or None.

        The caller holds ``guard``, and publishes the result after it.
        """
        while len(self.getters) > 0:
            candidate = self.getters.pop(0)
            if candidate.try_claim_value(item):
                return candidate
        return cast(Promise, None)

    def _admit(self) -> Promise:
        """Move the item of the first live putter into a free place.

        The caller holds ``guard``, and publishes the result after it.
        """
        while len(self.putters) > 0 and len(self.items) < self.maxsize:
            candidate = self.putters.pop(0)
            item = self.putter_items.pop(0)
            if candidate.try_claim_value(True):
                self.items.append(item)
                self.unfinished = self.unfinished + 1
                self.finished.clear()
                return candidate
        return cast(Promise, None)

    def put_nowait(self, item: Object) -> None:
        woke = cast(Promise, None)
        self.guard.acquireUninterruptibly()
        try:
            woke = self._give(item)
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
            woke = self._give(item)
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
            try:
                await wait_put
            except CancelledError:
                self._undo_put(putter, item)
                raise

    def _undo_put(self, putter: Promise, item: Object) -> None:
        """Take the item of a cancelled ``put`` back out of the queue.

        When a getter already has the item, the ``put`` is done, and nothing
        changes here.
        """
        woke = cast(Promise, None)
        self.guard.acquireUninterruptibly()
        try:
            at = _last_index(cast(ArrayList, self.putters), putter)
            if at >= 0:
                self.putters.pop(at)
                self.putter_items.pop(at)
                return
            if putter.error is not None:
                return
            at = _last_index(self.items, item)
            if at < 0:
                return
            self.items.pop(at)
            self.unfinished = self.unfinished - 1
            woke = self._admit()
            if self.unfinished == 0:
                self.finished.set()
        finally:
            self.guard.release()
        if woke is not None:
            woke.finish_publish()

    def get_nowait(self) -> Object:
        woke = cast(Promise, None)
        item = cast(Object, None)
        self.guard.acquireUninterruptibly()
        try:
            if len(self.items) == 0:
                raise QueueEmpty()
            item = self.items.pop(0)
            woke = self._admit()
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
                woke = self._admit()
            else:
                getter = Promise()
                self.getters.append(getter)
        finally:
            self.guard.release()
        if woke is not None:
            woke.finish_publish()
        if getter is not None:
            wait_get: Promise[Object] = getter  # ty: ignore[invalid-type-form]
            try:
                return await wait_get  # ty: ignore[invalid-await]
            except CancelledError:
                self._undo_get(getter)
                raise
        return item

    def _undo_get(self, getter: Promise) -> None:
        """Pass on the item of a cancelled ``get``, or put it back in front."""
        woke = cast(Promise, None)
        self.guard.acquireUninterruptibly()
        try:
            at = _last_index(cast(ArrayList, self.getters), getter)
            if at >= 0:
                self.getters.pop(at)
                return
            if getter.error is not None:
                return
            woke = self._give(getter.value)
            if woke is None:
                self.items.insert(0, getter.value)
        finally:
            self.guard.release()
        if woke is not None:
            woke.finish_publish()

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
    inner: Promise

    def __init__(self, inner: Promise) -> None:
        self.inner = inner

    def run(self) -> None:
        self.inner.cancel_from(self)


async def wait_for(awaitable: Promise, timeout: float | None) -> Object:
    """Cancel ``awaitable`` after ``timeout`` seconds, and wait until it ends.

    A value that it still returns is the result, as in CPython.
    """
    inner: Promise[Object] = awaitable  # ty: ignore[invalid-type-form]
    limit = _WaitForTimeout(awaitable)
    timer = cast(Object, None)
    if timeout is not None and not awaitable.done():
        if timeout <= 0.0:
            limit.run()
        else:
            ms = int(timeout * 1000.0)
            if ms <= 0:
                ms = 1
            timer = schedule_delay(ms, limit)
    try:
        return await inner  # ty: ignore[invalid-await]
    except CancelledError as exc:
        # A cancel from another task wins over the time limit.
        if awaitable.cancelled() and awaitable.cancelled_by(limit):
            raise TimeoutError("timed out") from exc
        raise
    finally:
        cancel_delay(timer)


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
    fired: bool
    exited: bool
    guard: JavaSemaphore

    def __init__(self, delay: float | None) -> None:
        self.delay = delay
        self.task = cast(Promise, None)
        self.handle = cast(Object, None)
        self.fired = False
        self.exited = False
        self.guard = JavaSemaphore(1)

    def expired(self) -> bool:
        self.guard.acquireUninterruptibly()
        try:
            return self.fired
        finally:
            self.guard.release()

    def _fire(self) -> None:
        self.guard.acquireUninterruptibly()
        try:
            # Cancel under the guard: none can come after ``__aexit__`` has it.
            if not self.exited:
                self.fired = True
                self.task.cancel_from(self)
        finally:
            self.guard.release()

    async def __aenter__(self) -> _Timeout:
        self.task = caller_task()
        if self.task is not None:
            self.task.forget_delivered_cancel()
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
        ours = False
        self.guard.acquireUninterruptibly()
        try:
            self.exited = True
            if self.fired:
                if self.task.retract_cancel(self):
                    self.fired = False
                else:
                    ours = self.task.cancelled_by(self)
        finally:
            self.guard.release()
        cancel_delay(self.handle)
        if ours and isinstance(exc_value, CancelledError):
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
        """Record the end of ``task`` one time. The first error stops the group.

        The watcher and ``__aexit__`` both call this. The first call takes the
        task out of ``tasks``, so the second call does nothing.
        """
        failed = False
        self.guard.acquireUninterruptibly()
        try:
            at = _last_index(cast(ArrayList, self.tasks), task)
            if at < 0:
                return
            self.tasks.pop(at)
            err = task.error
            if err is None or isinstance(err, CancelledError):
                return
            self.errors.append(err)
            if not self.aborting:
                self.aborting = True
                failed = True
                # Under the guard: none can come after ``__aexit__`` has it.
                if self.parent is not None:
                    self.parent.cancel_from(self)
        finally:
            self.guard.release()
        if failed:
            self._cancel_all()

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
        cancel_all(cast(ArrayList, to_cancel))

    def _first_task(self) -> Promise:
        self.guard.acquireUninterruptibly()
        try:
            if len(self.tasks) == 0:
                return cast(Promise, None)
            return self.tasks[0]
        finally:
            self.guard.release()

    async def __aenter__(self) -> TaskGroup:
        self.parent = caller_task()
        if self.parent is not None:
            self.parent.forget_delivered_cancel()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool:
        self.guard.acquireUninterruptibly()
        try:
            # Our own cancel did its work: the body has ended.
            if self.parent is not None:
                self.parent.retract_cancel(self)
            self.parent = cast(Promise, None)
        finally:
            self.guard.release()
        if exc_value is not None:
            self._cancel_all()
        held = cast(Throwable, None)
        while True:
            task = self._first_task()
            if task is None:
                break
            if task.done():
                self._on_task_done(task)
                continue
            # Wait on a gate, not on the child. So a cancel here comes from
            # outside, and is never the cancel or the error of a child.
            gate: Promise[Object] = Promise()  # ty: ignore[invalid-type-form]
            if not task.then(_CompleteSleep(gate, cast(Object, None))):
                continue
            try:
                await gate  # ty: ignore[invalid-await]
            except CancelledError as exc:
                held = cast(Throwable, exc)
                self._cancel_all()
        if exc_value is not None and not isinstance(exc_value, CancelledError):
            body_error = cast(Throwable, exc_value)
            if _last_index(self.errors, body_error) < 0:
                self.errors.append(body_error)
        if len(self.errors) > 0:
            raise ExceptionGroup("unhandled errors in a TaskGroup", list(self.errors))
        if held is not None:
            raise held
        return False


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


_DNS_MAX_CONCURRENT: int = 4
_DNS_DEFAULT_TTL_MS: int = 10000
_WRITE_HIGH_WATER: int = 65536
_CMD_ARM: int = 1
_CMD_CANCEL: int = 2
_CMD_CLOSE: int = 3
_CMD_WATCH_IDLE: int = 4
_CMD_UNWATCH_IDLE: int = 5


def _parse_ipv4_literal(host: str) -> bytes | None:
    parts = host.split(".")
    if len(parts) != 4:
        return None
    out = ByteArrayOutputStream()
    i = 0
    while i < 4:
        p = parts[i]
        if len(p) == 0 or len(p) > 3:
            return None
        j = 0
        val = 0
        while j < len(p):
            c = ord(p[j])
            if c < 48 or c > 57:
                return None
            val = val * 10 + (c - 48)
            j = j + 1
        if val > 255:
            return None
        out.write(val)
        i = i + 1
    return out.toByteArray()


class _DnsJob(Runnable):
    resolver: _DnsResolver
    key: str
    host: str
    ttl_ms: int
    waiters: ArrayList

    def __init__(
        self, resolver: _DnsResolver, key: str, host: str, ttl_ms: int
    ) -> None:
        self.resolver = resolver
        self.key = key
        self.host = host
        self.ttl_ms = ttl_ms
        self.waiters = ArrayList()

    def run(self) -> None:
        job: _DnsJob | None = self
        while job is not None:
            addrs: ArrayList | None = None
            err: Throwable | None = None
            try:
                found = InetAddress.getAllByName(job.host)
                out = ArrayList()
                i = 0
                n = len(found)
                while i < n:
                    out.add(found[i])
                    i = i + 1
                addrs = out
            except Throwable as exc:
                err = exc
            job = job.resolver._finish_job(job, addrs, err)


class _CancelDnsWaiter(Runnable):
    resolver: _DnsResolver
    job: _DnsJob
    target: Promise

    def __init__(
        self, resolver: _DnsResolver, job: _DnsJob, target: Promise
    ) -> None:
        self.resolver = resolver
        self.job = job
        self.target = target

    def run(self) -> None:
        self.resolver._remove_waiter(self.job, self.target)


class _DnsEntry:
    addrs: ArrayList
    exp_ms: int

    def __init__(self, addrs: ArrayList, exp_ms: int) -> None:
        self.addrs = addrs
        self.exp_ms = exp_ms


class _DnsResolver:
    """Single-flight DNS resolver capped at 4 concurrent I/O lookups."""

    guard: JavaSemaphore
    in_flight: int
    pending: ArrayList
    active: HashMap
    cache: HashMap

    def __init__(self) -> None:
        self.guard = JavaSemaphore(1, True)
        self.in_flight = 0
        self.pending = ArrayList()
        self.active = HashMap()
        self.cache = HashMap()

    def _remove_waiter(self, job: _DnsJob, target: Promise) -> None:
        self.guard.acquireUninterruptibly()
        try:
            idx = _last_index(job.waiters, target)
            if idx >= 0:
                job.waiters.remove(idx)
        finally:
            self.guard.release()

    def _finish_job(
        self, job: _DnsJob, addrs: ArrayList | None, err: Throwable | None
    ) -> _DnsJob | None:
        next_job: _DnsJob | None = None
        waiters = ArrayList()
        self.guard.acquireUninterruptibly()
        try:
            self.active.remove(job.key)
            if addrs is not None and job.ttl_ms > 0:
                exp = int(System.currentTimeMillis()) + job.ttl_ms
                self.cache.put(job.key, cast(Object, _DnsEntry(addrs, exp)))
            i = 0
            n = job.waiters.size()
            while i < n:
                waiters.add(job.waiters.get(i))
                i = i + 1
            job.waiters.clear()
            if self.pending.size() > 0:
                next_job = cast(_DnsJob, self.pending.remove(0))
            else:
                self.in_flight = self.in_flight - 1
        finally:
            self.guard.release()
        i = 0
        n = waiters.size()
        while i < n:
            w = cast(Promise, waiters.get(i))
            if err is not None:
                w.try_fail(err)
            else:
                w.try_complete(cast(Object, addrs))
            i = i + 1
        return next_job

    async def resolve(
        self, host: str, ttl_ms: int = _DNS_DEFAULT_TTL_MS
    ) -> ArrayList:
        ipv4 = _parse_ipv4_literal(host)
        if ipv4 is not None:
            out = ArrayList()
            out.add(InetAddress.getByAddress(ipv4))
            return out
        if ":" in host:
            bare = host
            if bare.startswith("[") and bare.endswith("]"):
                bare = bare[1 : len(bare) - 1]
            found = InetAddress.getAllByName(bare)
            out = ArrayList()
            i = 0
            n = len(found)
            while i < n:
                out.add(found[i])
                i = i + 1
            return out
        key = host.lower()
        target: Promise[ArrayList] = Promise()  # ty: ignore[invalid-type-form]
        start_job: _DnsJob | None = None
        cached: ArrayList | None = None
        self.guard.acquireUninterruptibly()
        try:
            if ttl_ms > 0:
                entry_obj = self.cache.get(key)
                if entry_obj is not None:
                    entry = cast(_DnsEntry, entry_obj)
                    if int(System.currentTimeMillis()) - entry.exp_ms < 0:
                        cached = entry.addrs
            if cached is None:
                existing = self.active.get(key)
                if existing is not None:
                    job = cast(_DnsJob, existing)
                    job.waiters.add(target)
                    target.set_cancel_hook(_CancelDnsWaiter(self, job, target))
                else:
                    job = _DnsJob(self, key, host, ttl_ms)
                    job.waiters.add(target)
                    target.set_cancel_hook(_CancelDnsWaiter(self, job, target))
                    self.active.put(key, job)
                    if self.in_flight < _DNS_MAX_CONCURRENT:
                        self.in_flight = self.in_flight + 1
                        start_job = job
                    else:
                        self.pending.add(job)
        finally:
            self.guard.release()
        if cached is not None:
            return cached
        if start_job is not None:
            submit_io(start_job)
        return await target  # ty: ignore[invalid-await]


def _get_dns() -> _DnsResolver:
    found = slot_get("asyncio.dns")
    if found is not None:
        return cast(_DnsResolver, found)
    guard = slot_lock("asyncio.dns")
    guard.acquireUninterruptibly()
    try:
        found = slot_get("asyncio.dns")
        if found is None:
            dns = _DnsResolver()
            slot_set("asyncio.dns", cast(Object, dns))
            return dns
        return cast(_DnsResolver, found)
    finally:
        guard.release()


def _as_promise(obj: Object) -> Promise:
    return cast(Promise, obj)


def _resolve_ssl_arg(ssl: Object | None) -> SSLContext | None:
    if ssl is None:
        return None
    if isinstance(ssl, SSLContext):
        return cast(SSLContext, cast(Object, ssl))
    if isinstance(ssl, bool):
        return create_default_context() if bool(ssl) else None
    return None


class _SelCmd:
    kind: int
    conn: _NioConn
    op: int
    waiter: Object | None

    def __init__(
        self, kind: int, conn: _NioConn, op: int, waiter: Object | None
    ) -> None:
        self.kind = kind
        self.conn = conn
        self.op = op
        self.waiter = waiter


class _CancelSelOp(Runnable):
    sel: _NioSelector
    conn: _NioConn
    op: int
    waiter: Promise

    def __init__(
        self, sel: _NioSelector, conn: _NioConn, op: int, waiter: Promise
    ) -> None:
        self.sel = sel
        self.conn = conn
        self.op = op
        self.waiter = waiter

    def run(self) -> None:
        self.sel.enqueue(_SelCmd(_CMD_CANCEL, self.conn, self.op, self.waiter))


class _SelectorHolder:
    guard: JavaSemaphore
    current: _NioSelector | None

    def __init__(self) -> None:
        self.guard = JavaSemaphore(1, True)
        self.current = None

    def get(self) -> _NioSelector:
        cur = self.current
        if cur is not None and cur.alive.get():
            return cur
        self.guard.acquireUninterruptibly()
        try:
            cur = self.current
            if cur is not None and cur.alive.get():
                return cur
            created = _NioSelector(self)
            self.current = created
            t = Thread(created, "asyncio-select")
            t.setDaemon(True)
            t.start()
            return created
        finally:
            self.guard.release()

    def clear_if(self, dead: _NioSelector) -> None:
        self.guard.acquireUninterruptibly()
        try:
            if self.current is dead:
                self.current = None
        finally:
            self.guard.release()


class _NioSelector(Runnable):
    """Single daemon thread owning all Selector keys and channel closes."""

    holder: _SelectorHolder
    selector: Selector
    pending: ConcurrentLinkedQueue
    alive: AtomicBoolean

    def __init__(self, holder: _SelectorHolder) -> None:
        self.holder = holder
        self.selector = Selector.open()
        self.pending = ConcurrentLinkedQueue()
        self.alive = AtomicBoolean(True)

    def _complete_waiter(
        self, waiter: Object | None, kind: int, err: Throwable
    ) -> None:
        if waiter is None or not isinstance(waiter, Promise):
            return
        pw = _as_promise(waiter)
        if kind == _CMD_CLOSE:
            pw.try_complete(cast(Object, None))
        else:
            pw.try_fail(err)

    def enqueue(self, cmd: _SelCmd) -> None:
        if not self.alive.get():
            self._complete_waiter(
                cmd.waiter,
                cmd.kind,
                cast(Throwable, IOException("selector closed")),
            )
            return
        self.pending.add(cmd)
        self.selector.wakeup()

    def run(self) -> None:
        try:
            while self.alive.get():
                self._drain_pending()
                self.selector.select()
                self._drain_pending()
                selected = self.selector.selectedKeys()
                if selected.size() > 0:
                    arr = selected.toArray()
                    selected.clear()
                    i = 0
                    n = len(arr)
                    while i < n:
                        self._dispatch_key(cast(SelectionKey, arr[i]))
                        i = i + 1
        except Throwable as exc:
            self._fail_all(exc)

    def _drain_pending(self) -> None:
        while True:
            item = self.pending.poll()
            if item is None:
                return
            self._apply_cmd(cast(_SelCmd, item))

    def _apply_cmd(self, cmd: _SelCmd) -> None:
        conn = cmd.conn
        try:
            if cmd.kind == _CMD_CLOSE:
                self._close_conn(conn, cmd.waiter)
                return
            if cmd.kind == _CMD_CANCEL:
                self._cancel_op(conn, cmd.op, cmd.waiter)
                return
            if cmd.kind == _CMD_UNWATCH_IDLE:
                if conn.idle_cb is cmd.waiter:
                    conn.idle_cb = None
                    if (
                        conn.key is not None
                        and conn.key.isValid()
                        and conn.read_waiter is None
                    ):
                        conn.key.interestOps(
                            conn.key.interestOps() & ~SelectionKey.OP_READ
                        )
                return
            if conn.closed:
                if cmd.waiter is not None:
                    if cmd.kind == _CMD_WATCH_IDLE:
                        cast(Runnable, cmd.waiter).run()
                    elif isinstance(cmd.waiter, Promise):
                        _as_promise(cmd.waiter).try_fail(
                            cast(Throwable, IOException("connection closed"))
                        )
                return
            if conn.key is None:
                conn.key = conn.ch.register(self.selector, 0, conn)
            if not conn.key.isValid():
                self._fail_conn(
                    conn, cast(Throwable, IOException("selection key invalid"))
                )
                return
            if cmd.kind == _CMD_WATCH_IDLE:
                conn.idle_cb = cast(Runnable, cmd.waiter)
                conn.key.interestOps(
                    conn.key.interestOps() | SelectionKey.OP_READ
                )
                return
            # _CMD_ARM
            waiter = cast(Promise, cmd.waiter)
            if waiter.cancelled():
                return
            if cmd.op == SelectionKey.OP_CONNECT:
                conn.connect_waiter = waiter
            elif cmd.op == SelectionKey.OP_READ:
                conn.read_waiter = waiter
            elif cmd.op == SelectionKey.OP_WRITE:
                conn.write_waiter = waiter
            conn.key.interestOps(conn.key.interestOps() | cmd.op)
        except Throwable as exc:
            self._fail_conn(conn, exc)
            self._complete_waiter(cmd.waiter, cmd.kind, exc)

    def _cancel_op(
        self, conn: _NioConn, op: int, waiter: Object | None
    ) -> None:
        cleared = False
        if op == SelectionKey.OP_CONNECT and conn.connect_waiter is waiter:
            conn.connect_waiter = None
            cleared = True
        elif op == SelectionKey.OP_READ and conn.read_waiter is waiter:
            conn.read_waiter = None
            cleared = True
        elif op == SelectionKey.OP_WRITE and conn.write_waiter is waiter:
            conn.write_waiter = None
            cleared = True
        if cleared and conn.key is not None and conn.key.isValid():
            if op == SelectionKey.OP_READ and conn.idle_cb is not None:
                return
            conn.key.interestOps(conn.key.interestOps() & ~op)

    def _close_conn(self, conn: _NioConn, done: Object | None) -> None:
        conn.closed = True
        conn.idle_cb = None
        if conn.key is not None:
            try:  # noqa: SIM105
                conn.key.cancel()
            except Throwable:
                pass
            conn.key = None
        try:  # noqa: SIM105
            conn.ch.close()
        except Throwable:
            pass
        err = cast(Throwable, IOException("connection closed"))
        self._fail_waiters(conn, err)
        if done is not None and isinstance(done, Promise):
            _as_promise(done).try_complete(cast(Object, None))

    def _fail_waiters(self, conn: _NioConn, err: Throwable) -> None:
        cw = conn.connect_waiter
        rw = conn.read_waiter
        ww = conn.write_waiter
        conn.connect_waiter = None
        conn.read_waiter = None
        conn.write_waiter = None
        if cw is not None:
            cw.try_fail(err)
        if rw is not None:
            rw.try_fail(err)
        if ww is not None:
            ww.try_fail(err)

    def _fail_conn(self, conn: _NioConn, err: Throwable) -> None:
        conn.closed = True
        cb = conn.idle_cb
        conn.idle_cb = None
        if conn.key is not None:
            try:  # noqa: SIM105
                conn.key.cancel()
            except Throwable:
                pass
            conn.key = None
        try:  # noqa: SIM105
            conn.ch.close()
        except Throwable:
            pass
        self._fail_waiters(conn, err)
        if cb is not None:
            cb.run()

    def _dispatch_key(self, key: SelectionKey) -> None:
        att = key.attachment()
        if att is None:
            return
        conn = cast(_NioConn, att)
        try:
            if not key.isValid():
                self._fail_conn(
                    conn,
                    cast(Throwable, IOException("selection key cancelled")),
                )
                return
            ready = key.readyOps()
            cur = key.interestOps()
            # Clear ready ops before completing waiters (one interest at a time).
            key.interestOps(cur & ~ready)
            if (ready & SelectionKey.OP_CONNECT) != 0:
                cw = conn.connect_waiter
                conn.connect_waiter = None
                if cw is not None:
                    cw.try_complete(cast(Object, None))
            if (ready & SelectionKey.OP_READ) != 0:
                rw = conn.read_waiter
                conn.read_waiter = None
                if rw is not None:
                    rw.try_complete(cast(Object, None))
                else:
                    cb = conn.idle_cb
                    conn.idle_cb = None
                    if cb is not None:
                        cb.run()
            if (ready & SelectionKey.OP_WRITE) != 0:
                ww = conn.write_waiter
                conn.write_waiter = None
                if ww is not None:
                    ww.try_complete(cast(Object, None))
        except Throwable as exc:
            self._fail_conn(conn, exc)

    def _fail_all(self, exc: Throwable) -> None:
        self.alive.set(False)
        self.holder.clear_if(self)
        while True:
            item = self.pending.poll()
            if item is None:
                break
            cmd = cast(_SelCmd, item)
            self._complete_waiter(cmd.waiter, cmd.kind, exc)
        try:
            all_keys = self.selector.keys().toArray()
            i = 0
            n = len(all_keys)
            while i < n:
                k = cast(SelectionKey, all_keys[i])
                att = k.attachment()
                if att is not None:
                    self._fail_conn(cast(_NioConn, att), exc)
                i = i + 1
        except Throwable:
            pass
        try:  # noqa: SIM105
            self.selector.close()
        except Throwable:
            pass


def _get_selector() -> _NioSelector:
    found = slot_get("asyncio.sel_holder")
    if found is not None:
        return cast(_SelectorHolder, found).get()
    guard = slot_lock("asyncio.sel_holder")
    guard.acquireUninterruptibly()
    try:
        found = slot_get("asyncio.sel_holder")
        if found is None:
            holder = _SelectorHolder()
            slot_set("asyncio.sel_holder", cast(Object, holder))
            return holder.get()
        return cast(_SelectorHolder, found).get()
    finally:
        guard.release()


class _NioConn:
    """Non-blocking TCP + optional SSLEngine transport on the shared Selector."""

    ch: SocketChannel
    sel: _NioSelector
    key: SelectionKey | None
    connect_waiter: Promise | None
    read_waiter: Promise | None
    write_waiter: Promise | None
    idle_cb: Runnable | None
    closed: bool
    closing_flag: AtomicBoolean
    close_done: Promise[None] | None  # ty: ignore[invalid-type-form]
    close_after_flush: bool
    eof_after_flush: bool
    host: str
    port: int
    engine: SSLEngine | None
    ssl_ctx: SSLContext | None
    ssl_guard: JavaSemaphore
    net_in: ByteBuffer | None
    tls_eof: bool
    write_guard: JavaSemaphore
    out_chunks: ArrayList
    out_offset: int
    out_bytes: int
    write_err: Throwable | None
    flushing: bool
    drain_waiters: ArrayList

    def __init__(
        self, ch: SocketChannel, sel: _NioSelector, host: str, port: int
    ) -> None:
        self.ch = ch
        self.sel = sel
        self.key = None
        self.connect_waiter = None
        self.read_waiter = None
        self.write_waiter = None
        self.idle_cb = None
        self.closed = False
        self.closing_flag = AtomicBoolean(False)
        self.close_done = None
        self.close_after_flush = False
        self.eof_after_flush = False
        self.host = host
        self.port = port
        self.engine = None
        self.ssl_ctx = None
        self.ssl_guard = JavaSemaphore(1, True)
        self.net_in = None
        self.tls_eof = False
        self.write_guard = JavaSemaphore(1, True)
        self.out_chunks = ArrayList()
        self.out_offset = 0
        self.out_bytes = 0
        self.write_err = None
        self.flushing = False
        self.drain_waiters = ArrayList()

    def is_tls(self) -> bool:
        return self.engine is not None

    def is_closing(self) -> bool:
        return self.closing_flag.get()

    def buffered_bytes(self) -> int:
        self.write_guard.acquireUninterruptibly()
        try:
            return self.out_bytes
        finally:
            self.write_guard.release()

    def watch_idle(self, callback: Runnable) -> None:
        self.sel.enqueue(_SelCmd(_CMD_WATCH_IDLE, self, 0, callback))

    def unwatch_idle(self, callback: Runnable) -> None:
        self.sel.enqueue(_SelCmd(_CMD_UNWATCH_IDLE, self, 0, callback))

    async def _wait_op(self, op: int) -> None:
        target: Promise[None] = Promise()  # ty: ignore[invalid-type-form]
        target.set_cancel_hook(_CancelSelOp(self.sel, self, op, target))
        self.sel.enqueue(_SelCmd(_CMD_ARM, self, op, target))
        await target  # ty: ignore[invalid-await]

    async def finish_connect(self) -> None:
        while not self.ch.finishConnect():
            await self._wait_op(SelectionKey.OP_CONNECT)
        try:  # noqa: SIM105
            self.ch.socket().setTcpNoDelay(True)
        except Throwable:
            pass

    async def _write_net_buf(self, net_buf: ByteBuffer) -> None:
        while net_buf.hasRemaining():
            n = self.ch.write(net_buf)
            if n == 0:
                await self._wait_op(SelectionKey.OP_WRITE)

    async def _read_raw_into(self, dst: ByteBuffer) -> int:
        while True:
            n = self.ch.read(dst)
            if n != 0:
                return n
            await self._wait_op(SelectionKey.OP_READ)

    def _run_delegated_tasks(self, engine: SSLEngine) -> None:
        while True:
            task = engine.getDelegatedTask()
            if task is None:
                return
            task.run()

    def _pkt_size(self, eng: SSLEngine) -> int:
        sz = eng.getSession().getPacketBufferSize()
        return 16665 if sz < 16665 else sz

    def _app_size(self, eng: SSLEngine) -> int:
        sz = eng.getSession().getApplicationBufferSize()
        return 16384 if sz < 16384 else sz

    def _grow_net_in(self, eng: SSLEngine, buf: ByteBuffer) -> ByteBuffer:
        cap = self._pkt_size(eng)
        if cap <= buf.capacity():
            cap = buf.capacity() * 2
        grown = ByteBuffer.allocate(cap)
        buf.flip()
        grown.put(buf)
        return grown

    async def _hs_wrap(self, engine: SSLEngine) -> str:
        empty = ByteBuffer.allocate(0)
        net_out = ByteBuffer.allocate(self._pkt_size(engine))
        while True:
            net_out.clear()
            res = engine.wrap(empty, net_out)
            st = res.getStatus().name()
            if st == "BUFFER_OVERFLOW":
                cap = self._pkt_size(engine)
                if cap <= net_out.capacity():
                    cap = net_out.capacity() * 2
                net_out = ByteBuffer.allocate(cap)
                continue
            if st == "CLOSED":
                raise EOFException("TLS closed during handshake")
            net_out.flip()
            await self._write_net_buf(net_out)
            return res.getHandshakeStatus().name()

    async def _hs_unwrap(
        self, engine: SSLEngine, net_in: ByteBuffer
    ) -> tuple[str, ByteBuffer]:
        app_tmp = ByteBuffer.allocate(self._app_size(engine))
        while True:
            if net_in.position() == 0:
                n = await self._read_raw_into(net_in)
                if n < 0:
                    raise EOFException("EOF during TLS handshake")
            net_in.flip()
            res = engine.unwrap(net_in, app_tmp)
            net_in.compact()
            st = res.getStatus().name()
            if st == "BUFFER_UNDERFLOW":
                if net_in.remaining() == 0:
                    net_in = self._grow_net_in(engine, net_in)
                n = await self._read_raw_into(net_in)
                if n < 0:
                    raise EOFException("EOF during TLS handshake")
                return (engine.getHandshakeStatus().name(), net_in)
            if st == "BUFFER_OVERFLOW":
                cap = self._app_size(engine)
                if cap <= app_tmp.capacity():
                    cap = app_tmp.capacity() * 2
                app_tmp = ByteBuffer.allocate(cap)
                continue
            if st == "CLOSED":
                raise EOFException("TLS closed during handshake")
            return (res.getHandshakeStatus().name(), net_in)

    async def start_tls(
        self, ssl_ctx: SSLContext, server_hostname: str
    ) -> None:
        engine = ssl_ctx.create_engine(server_hostname, self.port)  # ty: ignore[missing-attribute]
        needs_fallback_verify = False
        try:
            params = engine.getSSLParameters()
            params.setEndpointIdentificationAlgorithm("HTTPS")
            engine.setSSLParameters(params)
        except LinkageError:
            needs_fallback_verify = True
        except UnsupportedOperationException:
            needs_fallback_verify = True

        engine.beginHandshake()
        net_in = self.net_in
        if net_in is None:
            net_in = ByteBuffer.allocate(self._pkt_size(engine))
        hs = engine.getHandshakeStatus().name()
        while hs != "FINISHED" and hs != "NOT_HANDSHAKING":
            if hs == "NEED_TASK":
                self._run_delegated_tasks(engine)
                hs = engine.getHandshakeStatus().name()
            elif hs == "NEED_WRAP":
                hs = await self._hs_wrap(engine)
            elif hs == "NEED_UNWRAP":
                hs, net_in = await self._hs_unwrap(engine, net_in)
            else:
                hs = engine.getHandshakeStatus().name()

        if needs_fallback_verify:
            verifier = HttpsURLConnection.getDefaultHostnameVerifier()
            if not verifier.verify(server_hostname, engine.getSession()):
                self.close()
                raise SSLHandshakeException(
                    "Hostname verification failed for " + server_hostname
                )
        self.net_in = net_in if net_in.position() > 0 else None
        self.engine = engine
        self.ssl_ctx = ssl_ctx

    async def _read_plain(self, max_bytes: int) -> bytes:
        size = 16384 if (max_bytes <= 0 or max_bytes > 65536) else max_bytes
        buf = ByteBuffer.allocate(size)
        while True:
            n = self.ch.read(buf)
            if n > 0:
                return buf.array()[:n]
            if n < 0:
                return b""
            await self._wait_op(SelectionKey.OP_READ)

    async def _read_tls_more(self, eng: SSLEngine) -> bool:
        if self.net_in is None:
            self.net_in = ByteBuffer.allocate(self._pkt_size(eng))
        elif self.net_in.remaining() == 0:
            self.net_in = self._grow_net_in(eng, self.net_in)
        n = await self._read_raw_into(self.net_in)
        if n < 0:
            self.net_in = None
            self.tls_eof = True
            return False
        return True

    async def read_some(self, max_bytes: int = 16384) -> bytes:
        eng = self.engine
        if eng is None:
            return await self._read_plain(max_bytes)
        while not self.tls_eof:
            net_in = self.net_in
            if net_in is None:
                net_in = ByteBuffer.allocate(self._pkt_size(eng))
            if net_in.position() == 0:
                n = self.ch.read(net_in)
                if n == 0:
                    self.net_in = None
                    await self._wait_op(SelectionKey.OP_READ)
                    continue
                if n < 0:
                    self.net_in = None
                    self.tls_eof = True
                    return b""
            app_buf = ByteBuffer.allocate(self._app_size(eng))
            self.ssl_guard.acquireUninterruptibly()
            try:
                net_in.flip()
                res = eng.unwrap(net_in, app_buf)
                net_in.compact()
                st = res.getStatus().name()
                hs = res.getHandshakeStatus().name()
                produced = app_buf.position()
            finally:
                self.ssl_guard.release()
            self.net_in = net_in if net_in.position() > 0 else None
            if hs == "NEED_TASK":
                self._run_delegated_tasks(eng)
            elif hs == "NEED_WRAP":
                await self._wrap_and_send(b"")
            if produced > 0:
                return app_buf.array()[:produced]
            if st == "CLOSED":
                self.tls_eof = True
                return b""
            if st == "BUFFER_UNDERFLOW" and not await self._read_tls_more(eng):
                return b""
        return b""

    async def _wrap_and_send(self, data: bytes) -> None:
        eng = self.engine
        if eng is None:
            return
        src = ByteBuffer.wrap(data)
        pkt_sz = eng.getSession().getPacketBufferSize()
        if pkt_sz < 16665:
            pkt_sz = 16665
        net_out = ByteBuffer.allocate(pkt_sz)
        while True:
            st = ""
            hs = ""
            self.ssl_guard.acquireUninterruptibly()
            try:
                net_out.clear()
                res = eng.wrap(src, net_out)
                st = res.getStatus().name()
                hs = res.getHandshakeStatus().name()
            finally:
                self.ssl_guard.release()
            if st == "BUFFER_OVERFLOW":
                cap = eng.getSession().getPacketBufferSize()
                if cap <= net_out.capacity():
                    cap = net_out.capacity() * 2
                net_out = ByteBuffer.allocate(cap)
                continue
            net_out.flip()
            if net_out.hasRemaining():
                await self._write_net_buf(net_out)
            if hs == "NEED_TASK":
                self._run_delegated_tasks(eng)
            if st == "CLOSED" or not src.hasRemaining():
                return

    def write(self, data: bytes) -> None:
        """Start sending ``data`` immediately; queue any unsent remainder."""
        if len(data) == 0:
            return
        if self.closing_flag.get():
            raise IOException("connection is closing")
        start_flush = False
        self.write_guard.acquireUninterruptibly()
        try:
            if self.write_err is not None:
                raise self.write_err
            self.out_chunks.add(data)
            self.out_bytes = self.out_bytes + len(data)
            # Plaintext fast path: send immediately without waiting for drain().
            if self.engine is None and not self.flushing:
                try:
                    while self.out_chunks.size() > 0:
                        head = cast(bytes, self.out_chunks.get(0))
                        rem = len(head) - self.out_offset
                        bb = ByteBuffer.wrap(head, self.out_offset, rem)
                        n = self.ch.write(bb)
                        if n <= 0:
                            break
                        self.out_bytes = self.out_bytes - n
                        self.out_offset = self.out_offset + n
                        if self.out_offset >= len(head):
                            self.out_chunks.remove(0)
                            self.out_offset = 0
                except Throwable as exc:
                    self.write_err = exc
                    self.out_chunks.clear()
                    self.out_offset = 0
                    self.out_bytes = 0
                    raise
            if self.out_bytes > 0 and not self.flushing:
                self.flushing = True
                start_flush = True
        finally:
            self.write_guard.release()
        if start_flush:
            _ = self._bg_flush()

    def _pop_drain_waiters_locked(self) -> ArrayList:
        wake = ArrayList()
        i = 0
        n = self.drain_waiters.size()
        while i < n:
            wake.add(self.drain_waiters.get(i))
            i = i + 1
        self.drain_waiters.clear()
        return wake

    def _wake_promises(self, items: ArrayList, err: Throwable | None) -> None:
        i = 0
        n = items.size()
        while i < n:
            w = cast(Promise, items.get(i))
            if err is not None:
                w.try_fail(err)
            else:
                w.try_complete(cast(Object, None))
            i = i + 1

    async def _send_one_chunk(self, chunk: bytes, off: int) -> int:
        if self.engine is None:
            rem = len(chunk) - off
            bb = ByteBuffer.wrap(chunk, off, rem)
            while bb.hasRemaining():
                n = self.ch.write(bb)
                if n == 0:
                    await self._wait_op(SelectionKey.OP_WRITE)
            return rem
        part = chunk if off == 0 else chunk[off:]
        await self._wrap_and_send(part)
        return len(part)

    async def _bg_flush(self) -> None:
        err: Throwable | None = None
        try:
            while True:
                chunk: bytes | None = None
                off = 0
                self.write_guard.acquireUninterruptibly()
                try:
                    if self.out_chunks.size() > 0:
                        chunk = cast(bytes, self.out_chunks.get(0))
                        off = self.out_offset
                finally:
                    self.write_guard.release()
                if chunk is None:
                    break
                sent = await self._send_one_chunk(chunk, off)
                wake: ArrayList | None = None
                self.write_guard.acquireUninterruptibly()
                try:
                    if self.out_chunks.size() > 0:
                        self.out_chunks.remove(0)
                    self.out_offset = 0
                    self.out_bytes = self.out_bytes - sent
                    if self.out_bytes < 0:
                        self.out_bytes = 0
                    if self.out_bytes <= _WRITE_HIGH_WATER:
                        wake = self._pop_drain_waiters_locked()
                finally:
                    self.write_guard.release()
                if wake is not None:
                    self._wake_promises(wake, None)
        except Throwable as exc:
            err = exc
        self._finish_flush(err)

    def _finish_flush(self, err: Throwable | None) -> None:
        do_close = False
        close_promise: Promise | None = None
        do_eof = False
        self.write_guard.acquireUninterruptibly()
        try:
            if err is not None:
                self.write_err = err
                self.out_chunks.clear()
                self.out_offset = 0
                self.out_bytes = 0
            self.flushing = False
            wake_all = self._pop_drain_waiters_locked()
            if self.eof_after_flush and err is None:
                self.eof_after_flush = False
                do_eof = True
            if self.close_after_flush:
                self.close_after_flush = False
                do_close = True
                close_promise = self.close_done
        finally:
            self.write_guard.release()
        self._wake_promises(wake_all, err)
        if do_eof:
            try:  # noqa: SIM105
                self.ch.socket().shutdownOutput()
            except Throwable:
                pass
        if do_close:
            self.sel.enqueue(_SelCmd(_CMD_CLOSE, self, 0, close_promise))

    async def drain(self) -> None:
        waiter: Promise[None] | None = None  # ty: ignore[invalid-type-form]
        self.write_guard.acquireUninterruptibly()
        try:
            if self.write_err is not None:
                raise self.write_err
            if self.out_bytes > _WRITE_HIGH_WATER:
                waiter = Promise()
                self.drain_waiters.add(waiter)
        finally:
            self.write_guard.release()
        if waiter is not None:
            await waiter  # ty: ignore[invalid-await]

    async def flush_all(self) -> None:
        """Wait until all currently queued write bytes have been sent."""
        while True:
            waiter: Promise[None] | None = None  # ty: ignore[invalid-type-form]
            self.write_guard.acquireUninterruptibly()
            try:
                if self.write_err is not None:
                    raise self.write_err
                if self.out_bytes > 0 or self.flushing:
                    waiter = Promise()
                    self.drain_waiters.add(waiter)
            finally:
                self.write_guard.release()
            if waiter is None:
                return
            await waiter  # ty: ignore[invalid-await]

    def write_eof(self) -> None:
        if self.engine is not None:
            raise RuntimeError("Cannot call write_eof() on TLS stream")
        now_eof = False
        self.write_guard.acquireUninterruptibly()
        try:
            if self.out_bytes > 0 or self.flushing:
                self.eof_after_flush = True
            else:
                now_eof = True
        finally:
            self.write_guard.release()
        if now_eof:
            try:  # noqa: SIM105
                self.ch.socket().shutdownOutput()
            except Throwable:
                pass

    def close(self) -> None:
        """Queue non-blocking close on the selector thread (safe from UI)."""
        if not self.closing_flag.compareAndSet(False, True):
            return
        done: Promise[None] = Promise()  # ty: ignore[invalid-type-form]
        immediate = False
        self.write_guard.acquireUninterruptibly()
        try:
            self.close_done = done
            if self.flushing and self.out_bytes > 0:
                self.close_after_flush = True
            else:
                immediate = True
        finally:
            self.write_guard.release()
        if immediate:
            self.sel.enqueue(_SelCmd(_CMD_CLOSE, self, 0, done))

    async def wait_closed(self) -> None:
        done: Promise[None] | None = None  # ty: ignore[invalid-type-form]
        self.write_guard.acquireUninterruptibly()
        try:
            done = self.close_done
        finally:
            self.write_guard.release()
        if done is not None:
            await done


def _find_bytes(haystack: bytes, needle: bytes, start: int) -> int:
    nlen = len(needle)
    limit = len(haystack) - nlen
    i = start
    while i <= limit:
        j = 0
        while j < nlen and haystack[i + j] == needle[j]:
            j = j + 1
        if j == nlen:
            return i
        i = i + 1
    return -1


class StreamReader:
    _conn: _NioConn
    _buf: bytes
    _eof: bool
    _limit: int

    def __init__(self, conn: _NioConn, limit: int = _LIMIT) -> None:
        self._conn = conn
        self._buf = b""
        self._eof = False
        self._limit = limit

    def at_eof(self) -> bool:
        return self._eof and len(self._buf) == 0

    def __aiter__(self) -> StreamReader:
        return self

    async def __anext__(self) -> bytes:
        line = await self.readline()
        if len(line) == 0:
            raise StopAsyncIteration()
        return line

    async def _fill(self) -> bool:
        if self._eof:
            return False
        # Pause reading at 2x limit; callers consume from _buf before refilling.
        chunk = await self._conn.read_some(16384)
        if len(chunk) == 0:
            self._eof = True
            return False
        self._buf = self._buf + chunk
        return True

    async def read(self, n: int = -1) -> bytes:
        """Read all until EOF, or wait for 1 to ``n`` bytes."""
        if n == 0:
            return b""
        if n < 0:
            out = ByteArrayOutputStream()
            if len(self._buf) > 0:
                out.write(self._buf, 0, len(self._buf))
                self._buf = b""
            while not self._eof:
                chunk = await self._conn.read_some(16384)
                if len(chunk) == 0:
                    self._eof = True
                    break
                out.write(chunk, 0, len(chunk))
            return out.toByteArray()
        if len(self._buf) == 0 and not self._eof:
            await self._fill()
        if len(self._buf) == 0:
            return b""
        if len(self._buf) <= n:
            res = self._buf
            self._buf = b""
            return res
        res = self._buf[:n]
        self._buf = self._buf[n:]
        return res

    async def readexactly(self, n: int) -> bytes:
        if n < 0:
            raise ValueError("readexactly size can not be less than zero")
        if n == 0:
            return b""
        while len(self._buf) < n:
            if not await self._fill():
                partial = self._buf
                self._buf = b""
                raise IncompleteReadError(partial, n)
        res = self._buf[:n]
        self._buf = self._buf[n:]
        return res

    async def readuntil(self, separator: bytes | None = None) -> bytes:
        sep = b"\n" if separator is None else separator
        sep_len = len(sep)
        if sep_len == 0:
            raise ValueError("Separator should be at least one-byte string")
        offset = 0
        while True:
            pos = _find_bytes(self._buf, sep, offset)
            if pos >= 0:
                if pos > self._limit:
                    raise LimitOverrunError(
                        "Separator is found, but chunk is longer than limit",
                        pos,
                    )
                end = pos + sep_len
                res = self._buf[:end]
                self._buf = self._buf[end:]
                return res
            consumed = len(self._buf) + 1 - sep_len
            if consumed > self._limit:
                raise LimitOverrunError(
                    "Separator is not found, and chunk exceed the limit",
                    consumed,
                )
            if len(self._buf) > sep_len:
                offset = len(self._buf) + 1 - sep_len
            if not await self._fill():
                partial = self._buf
                self._buf = b""
                raise IncompleteReadError(partial, None)

    async def readline(self) -> bytes:
        try:
            return await self.readuntil(b"\n")
        except IncompleteReadError as exc:
            return exc.partial
        except LimitOverrunError as exc:
            raise ValueError(str(exc)) from exc


class StreamWriter:
    _conn: _NioConn

    def __init__(self, conn: _NioConn) -> None:
        self._conn = conn

    def write(self, data: bytes) -> None:
        self._conn.write(data)

    def writelines(self, data: list[bytes]) -> None:
        i = 0
        n = len(data)
        while i < n:
            self._conn.write(data[i])
            i = i + 1

    async def drain(self) -> None:
        await self._conn.drain()

    def can_write_eof(self) -> bool:
        return not self._conn.is_tls()

    def write_eof(self) -> None:
        self._conn.write_eof()

    def is_closing(self) -> bool:
        return self._conn.is_closing()

    def close(self) -> None:
        self._conn.close()

    async def wait_closed(self) -> None:
        await self._conn.wait_closed()

    async def start_tls(
        self, sslcontext: SSLContext, server_hostname: str | None = None
    ) -> None:
        await self._conn.flush_all()
        host = (
            server_hostname if server_hostname is not None else self._conn.host
        )
        await self._conn.start_tls(sslcontext, host)

    def get_extra_info(
        self, name: str, default: Object | None = None
    ) -> Object | None:
        if name == "socket":
            return cast(Object, self._conn.ch.socket())
        if name == "ssl_object":
            if self._conn.engine is not None:
                return cast(Object, self._conn.engine)
            return default
        if name == "sslcontext":
            if self._conn.ssl_ctx is not None:
                return cast(Object, self._conn.ssl_ctx)
            return default
        if name == "peername":
            sock = self._conn.ch.socket()
            addr = sock.getInetAddress()
            if addr is None:
                return default
            return cast(Object, (addr.getHostAddress(), sock.getPort()))
        if name == "sockname":
            sock = self._conn.ch.socket()
            addr = sock.getLocalAddress()
            return cast(Object, (addr.getHostAddress(), sock.getLocalPort()))
        return default


async def open_connection(
    host: str,
    port: int,
    ssl: Object | None = None,
    limit: int = _LIMIT,
    server_hostname: str | None = None,
    ttl_dns_cache: int = _DNS_DEFAULT_TTL_MS,
) -> tuple[StreamReader, StreamWriter]:
    addrs = await _get_dns().resolve(host, ttl_dns_cache)
    sel = _get_selector()
    conn: _NioConn | None = None
    last_err: Throwable | None = None
    i = 0
    n = addrs.size()
    while i < n:
        addr = cast(InetAddress, addrs.get(i))
        ch = SocketChannel.open()
        ch.configureBlocking(False)
        cand = _NioConn(ch, sel, host, port)
        try:
            if not ch.connect(InetSocketAddress(addr, port)):
                await cand.finish_connect()
            else:
                try:  # noqa: SIM105
                    ch.socket().setTcpNoDelay(True)
                except Throwable:
                    pass
            conn = cand
            break
        except Throwable as exc:
            cand.close()
            last_err = exc
        i = i + 1
    if conn is None:
        if last_err is not None:
            raise last_err
        raise IOException("could not connect to " + host)

    ssl_ctx = _resolve_ssl_arg(ssl)
    if ssl_ctx is not None:
        sni = server_hostname if server_hostname is not None else host
        try:
            await conn.start_tls(ssl_ctx, sni)
        except Throwable:
            conn.close()
            raise
    return (StreamReader(conn, limit), StreamWriter(conn))
