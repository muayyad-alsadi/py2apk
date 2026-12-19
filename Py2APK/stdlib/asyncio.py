"""Tasks, sleep, and network streams.

``async def`` starts its work at the call, on a thread of the ``py2apk`` pool,
and ``await`` waits for the result. There is no event loop. The compiler writes
``run``, ``create_task``, and ``gather`` itself, so a result keeps its type.
"""

from __future__ import annotations

from ssl import SSLContext

from java.io import BufferedInputStream, ByteArrayOutputStream, OutputStream
from java.lang import Thread, Throwable
from java.net import InetSocketAddress, Socket
from py2apk import Promise


async def sleep(delay: float) -> None:
    if delay > 0:
        Thread.sleep(int(delay * 1000.0))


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
