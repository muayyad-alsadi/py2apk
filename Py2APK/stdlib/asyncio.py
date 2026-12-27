"""Tasks, sleep, locks, and network streams.

The ``py2apk`` pool starts 4 ready daemon threads, grows to a hard ceiling of
16, and queues extra tasks. A task that waits at ``await`` keeps no thread of
this pool. Blocking calls use other pools: reads and ``to_thread`` use one,
connect and write use one, and closing a socket uses one. On the UI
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
from java.util import ArrayList
from java.util.concurrent import Semaphore as JavaSemaphore
from py2apk import (
    CancelledError,
    ExceptionGroup,
    InvalidStateError,  # noqa: F401
    Promise,
    caller_task,
    cancel_all,
    cancel_delay,
    schedule_delay,
    submit,
    submit_io,
    submit_io_close,
    submit_io_write,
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


class _CloseSocket(Runnable):
    raw: Socket

    def __init__(self, raw: Socket) -> None:
        self.raw = raw

    def run(self) -> None:
        try:  # noqa: SIM105
            self.raw.close()
        except Throwable:
            pass


class _CancelSocket(Runnable):
    """A cancel hook. It runs on the timer or UI thread, so it must not block."""

    raw: Socket

    def __init__(self, raw: Socket) -> None:
        self.raw = raw

    def run(self) -> None:
        submit_io_close(_CloseSocket(self.raw))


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
                if octet != 10 and out.size() > _LIMIT:
                    raise ValueError(
                        "Separator is not found, and chunk exceed the limit"
                    )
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


def _restarts(sep: bytes) -> list[int]:
    """Return how much of ``sep`` still matches after a wrong byte.

    Item ``i`` is the length of the longest start of ``sep`` that is also the
    end of ``sep[: i + 1]``, and is shorter than it.
    """
    found: list[int] = [0]
    matched = 0
    index = 1
    while index < len(sep):
        while matched > 0 and sep[index] != sep[matched]:
            matched = found[matched - 1]
        if sep[index] == sep[matched]:
            matched = matched + 1
        found.append(matched)
        index = index + 1
    return found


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
            size = len(self.sep)
            restarts = _restarts(self.sep)
            matched = 0
            out = ByteArrayOutputStream()
            # The bytes stay in the stream when the limit ends the search.
            self.stream.mark(_LIMIT + size + 1)
            while matched < size:
                octet = self.stream.read()
                if octet < 0:
                    raise IncompleteReadError(out.toByteArray(), None)
                out.write(octet)
                while matched > 0 and octet != self.sep[matched]:
                    matched = restarts[matched - 1]
                if octet == self.sep[matched]:
                    matched = matched + 1
                consumed = out.size() + 1 - size
                if matched < size and consumed > _LIMIT:
                    self.stream.reset()
                    raise LimitOverrunError(
                        "Separator is not found, and chunk exceed the limit",
                        consumed,
                    )
            self.target.try_complete(out.toByteArray())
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
            target.set_cancel_hook(_CancelSocket(self.raw))
        submit_io(_ReadTask(self.stream, n, target))
        return await target  # ty: ignore[invalid-await]

    async def readline(self) -> bytes:
        target: Promise[bytes] = Promise()  # ty: ignore[invalid-type-form]
        if self.raw is not None:
            target.set_cancel_hook(_CancelSocket(self.raw))
        submit_io(_ReadlineTask(self.stream, target))
        return await target  # ty: ignore[invalid-await]

    async def readexactly(self, n: int) -> bytes:
        target: Promise[bytes] = Promise()  # ty: ignore[invalid-type-form]
        if self.raw is not None:
            target.set_cancel_hook(_CancelSocket(self.raw))
        submit_io(_ReadExactlyTask(self.stream, n, target))
        return await target  # ty: ignore[invalid-await]

    async def readuntil(self, separator: bytes | None = None) -> bytes:
        sep = b"\n" if separator is None else separator
        target: Promise[bytes] = Promise()  # ty: ignore[invalid-type-form]
        if self.raw is not None:
            target.set_cancel_hook(_CancelSocket(self.raw))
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
    """Send the last bytes on the write pool, then close on the close pool."""

    raw: Socket
    stream: OutputStream
    data: bytes
    target: Promise
    error: Throwable

    def __init__(
        self, raw: Socket, stream: OutputStream, data: bytes, target: Promise
    ) -> None:
        self.raw = raw
        self.stream = stream
        self.data = data
        self.target = target
        self.error = cast(Throwable, None)

    def start(self) -> None:
        if len(self.data) > 0:
            submit_io_write(self)
        else:
            submit_io_close(self)

    def run(self) -> None:
        if len(self.data) > 0:
            self._send()
            submit_io_close(self)
            return
        try:
            self.raw.close()
        except Throwable as exc:
            if self.error is None:
                self.error = exc
        if self.error is not None:
            self.target.try_fail(self.error)
        else:
            self.target.try_complete(cast(Object, None))

    def _send(self) -> None:
        try:
            self.stream.write(self.data, 0, len(self.data))
            self.stream.flush()
        except Throwable as exc:
            self.error = exc
        self.data = b""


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
        target.set_cancel_hook(_CancelSocket(self.raw))
        submit_io_write(_WriteTask(self.stream, data, target))
        await target  # ty: ignore[invalid-await]

    def is_closing(self) -> bool:
        return self.closing is not None

    def close(self) -> None:
        """Send what is left, then close the socket, on the I/O pools."""
        if self.closing is None:
            data = self.waiting.toByteArray()
            self.waiting.reset()
            target: Promise[None] = Promise()  # ty: ignore[invalid-type-form]
            self.closing = target
            _CloseWriterTask(self.raw, self.stream, data, target).start()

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
            submit_io_close(_CloseSocket(sock))
            self.target.try_fail(exc)


async def open_connection(
    host: str, port: int, ssl: SSLContext | None = None
) -> tuple[StreamReader, StreamWriter]:
    raw = Socket()
    target: Promise[tuple[StreamReader, StreamWriter]] = Promise()  # ty: ignore[invalid-type-form]
    target.set_cancel_hook(_CancelSocket(raw))
    submit_io_write(_ConnectTask(raw, host, port, ssl, target))
    return await target  # ty: ignore[invalid-await]
