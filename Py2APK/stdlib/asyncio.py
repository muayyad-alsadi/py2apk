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

from java.io import BufferedInputStream, ByteArrayOutputStream, OutputStream
from java.lang import Thread, Throwable
from java.net import InetSocketAddress, Socket
from java.net import SocketTimeoutException as TimeoutError  # noqa: A004, F401
from java.util.concurrent import Semaphore as JavaSemaphore
from java.util.concurrent.atomic import AtomicBoolean
from py2apk import Promise


async def sleep(delay: float) -> None:
    if delay > 0:
        Thread.sleep(int(delay * 1000.0))


class Semaphore:
    sem: JavaSemaphore

    def __init__(self, value: int = 1) -> None:
        if value < 0:
            raise ValueError("Semaphore initial value must be >= 0")
        self.sem = JavaSemaphore(value, True)

    async def acquire(self) -> bool:
        self.sem.acquireUninterruptibly()
        return True

    def release(self) -> None:
        self.sem.release()

    def locked(self) -> bool:
        return self.sem.availablePermits() == 0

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
    sem: JavaSemaphore
    bound: int

    def __init__(self, value: int = 1) -> None:
        if value < 0:
            raise ValueError("BoundedSemaphore initial value must be >= 0")
        self.sem = JavaSemaphore(value, True)
        self.bound = value

    async def acquire(self) -> bool:
        self.sem.acquireUninterruptibly()
        return True

    def release(self) -> None:
        if self.sem.availablePermits() >= self.bound:
            raise ValueError("Semaphore released too many times")
        self.sem.release()

    def locked(self) -> bool:
        return self.sem.availablePermits() == 0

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
    sem: JavaSemaphore
    held: AtomicBoolean

    def __init__(self) -> None:
        self.sem = JavaSemaphore(1, True)
        self.held = AtomicBoolean(False)

    async def acquire(self) -> bool:
        self.sem.acquireUninterruptibly()
        self.held.set(True)
        return True

    def release(self) -> None:
        if not self.held.compareAndSet(True, False):
            raise RuntimeError("Lock is not acquired.")
        self.sem.release()

    def locked(self) -> bool:
        return self.held.get()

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
