"""Tasks, sleep, locks, and network streams.

The ``py2apk`` pool starts 4 ready daemon threads, grows to a hard ceiling of
16, and queues extra tasks. Up to 16 requests can be open at one time.
``await`` on a known ``async def`` runs on the same pool thread. On the UI
thread, start an ``async def`` without waiting and update views with
``runOnUiThread``; calling ``asyncio.run`` there raises ``RuntimeError``.
There is no event loop. See ``docs/asyncio-threads.md`` for why.
"""

from __future__ import annotations

from ssl import SSLContext
from typing import cast

from java.io import BufferedInputStream, ByteArrayOutputStream, OutputStream
from java.lang import Object, Runnable, Throwable
from java.net import InetSocketAddress, Socket
from java.net import SocketTimeoutException as TimeoutError  # noqa: A004, F401
from java.util.concurrent import Semaphore as JavaSemaphore
from py2apk import Promise, cancel_delay, in_blocking_mode, schedule_delay, submit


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


class StreamReader:
    stream: BufferedInputStream

    def __init__(self, stream: BufferedInputStream) -> None:
        self.stream = stream

    async def read(self, n: int = -1) -> bytes:
        """Read all until the end, or wait for 1 to ``n`` bytes."""
        out = ByteArrayOutputStream()
        while out.size() != n:
            octet = self.stream.read()
            if octet < 0:
                break
            out.write(octet)
            if n > 0 and self.stream.available() == 0:
                break
        return out.toByteArray()

    async def readline(self) -> bytes:
        out = ByteArrayOutputStream()
        octet = 0
        while octet != 10:
            octet = self.stream.read()
            if octet < 0:
                break
            out.write(octet)
        return out.toByteArray()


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
        self._send()

    def _send(self) -> None:
        data = self.waiting.toByteArray()
        self.waiting.reset()
        self.stream.write(data, 0, len(data))
        self.stream.flush()

    def is_closing(self) -> bool:
        return self.closing is not None

    def close(self) -> None:
        """Send what is left, then close the socket, on a pool thread."""
        if self.closing is None:
            self.closing = self._finish()

    async def _finish(self) -> None:
        try:
            self._send()
        finally:
            self.raw.close()

    async def wait_closed(self) -> None:
        if self.closing is not None:
            await self.closing


async def open_connection(
    host: str, port: int, ssl: SSLContext | None = None
) -> tuple[StreamReader, StreamWriter]:
    raw = Socket()
    try:
        raw.connect(InetSocketAddress(host, port))
        if ssl is not None:
            raw = ssl.secured(raw, host, port)  # ty: ignore[missing-attribute]
        reader = StreamReader(BufferedInputStream(raw.getInputStream()))
        return reader, StreamWriter(raw)
    except Throwable:
        raw.close()
        raise
