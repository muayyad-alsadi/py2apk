"""Tests for the socket streams of ``asyncio`` on the JVM."""

from __future__ import annotations

import socketserver
import threading
import unittest
from contextlib import contextmanager
from typing import TYPE_CHECKING

from _compile_helpers import _run_jvm_case

if TYPE_CHECKING:
    from collections.abc import Generator


class _Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 200


@contextmanager
def _tcp_server(handler: type[socketserver.StreamRequestHandler]) -> Generator[int]:
    with _Server(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()


class _Echo(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        for line in self.rfile:
            self.wfile.write(line)


class _Parts(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        self.wfile.write(b"xaaab|a:::b::")
        self.wfile.write(b"y" * 65536 + b"##" + b"z" * 65537 + b"##")
        self.wfile.flush()
        _ = self.rfile.read()


class AsyncioStreamTests(unittest.TestCase):
    def test_sixty_four_waiting_readers_do_not_stop_a_write(self) -> None:
        with _tcp_server(_Echo) as port:
            source = f'''\
import asyncio


async def rd(r: asyncio.StreamReader) -> int:
    return len(await r.readline())


async def go() -> None:
    rs: list[asyncio.StreamReader] = []
    ws: list[asyncio.StreamWriter] = []
    for _ in range(64):
        r, w = await asyncio.open_connection("127.0.0.1", {port})
        rs.append(r)
        ws.append(w)
    ts = [asyncio.create_task(rd(r)) for r in rs]
    await asyncio.sleep(0.3)
    for w in ws:
        w.write(b"hi\\n")
        await w.drain()
    n = 0
    for t in ts:
        n += await t
    print("total", n)


def main(args: list[str]) -> None:
    asyncio.run(go())
'''
            _run_jvm_case(self, source, ["total 192"])

    def test_readuntil_separators_and_limit(self) -> None:
        with _tcp_server(_Parts) as port:
            source = f'''\
import asyncio


async def go() -> None:
    r, w = await asyncio.open_connection("127.0.0.1", {port})
    print(await r.readuntil(b"aab|"))
    print(await r.readuntil(b"::b"))
    print(await r.readuntil(b"::"))
    print(len(await r.readuntil(b"##")))
    try:
        await r.readuntil(b"##")
    except asyncio.LimitOverrunError as e:
        print("limit", e.consumed)
    print(len(await r.readexactly(65539)))
    w.close()
    await w.wait_closed()
    print("closed")


def main(args: list[str]) -> None:
    asyncio.run(go())
'''
            _run_jvm_case(
                self,
                source,
                ["b'xaaab|'", "b'a:::b'", "b'::'", "65538", "limit 65537", "65539", "closed"],
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
