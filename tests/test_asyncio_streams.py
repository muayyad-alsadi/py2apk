"""Tests for the socket streams of ``asyncio`` on the JVM."""

from __future__ import annotations

import socketserver
import ssl
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from _compile_helpers import _run_jvm_case, _temp_tls_cert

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

    def test_tls_open_connection_wrong_hostname_and_start_tls(self) -> None:
        with _temp_tls_cert() as cert:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(str(cert.cert_pem), str(cert.key_pem))

            class _TlsEcho(socketserver.StreamRequestHandler):
                def handle(self) -> None:
                    try:
                        tls_sock = ctx.wrap_socket(
                            self.connection, server_side=True
                        )
                    except ssl.SSLError:
                        return
                    try:
                        data = tls_sock.recv(1024)
                        if data:
                            tls_sock.sendall(b"TLS:" + data)
                    finally:
                        tls_sock.close()

            class _StartTlsEcho(socketserver.StreamRequestHandler):
                def handle(self) -> None:
                    line = self.rfile.readline()
                    if line == b"STARTTLS\n":
                        self.wfile.write(b"OK\n")
                        self.wfile.flush()
                        tls_sock = ctx.wrap_socket(
                            self.connection, server_side=True
                        )
                        try:
                            data = tls_sock.recv(1024)
                            if data:
                                tls_sock.sendall(b"UPGRADED:" + data)
                        finally:
                            tls_sock.close()

            with _tcp_server(_TlsEcho) as tls_port, _tcp_server(_StartTlsEcho) as up_port:
                source = f'''\
import asyncio
import ssl


async def go() -> None:
    sctx = ssl.create_default_context()
    r, w = await asyncio.open_connection("localhost", {tls_port}, ssl=sctx)
    w.write(b"hello\\n")
    await w.drain()
    print((await r.readline()).decode("utf-8").strip())
    print("can_eof_tls", w.can_write_eof())
    print("has_ssl_obj", w.get_extra_info("ssl_object") is not None)
    w.close()
    await w.wait_closed()

    rejected = False
    try:
        r2, w2 = await asyncio.open_connection(
            "127.0.0.1", {tls_port}, ssl=sctx, server_hostname="wrong.example"
        )
        w2.close()
    except Exception:
        rejected = True
    print("wrong_host_rejected", rejected)

    r3, w3 = await asyncio.open_connection("127.0.0.1", {up_port})
    w3.write(b"STARTTLS\\n")
    await w3.drain()
    print((await r3.readline()).decode("utf-8").strip())
    await w3.start_tls(sctx, server_hostname="localhost")
    w3.write(b"secret\\n")
    await w3.drain()
    print((await r3.readline()).decode("utf-8").strip())
    w3.close()
    await w3.wait_closed()


def main(args: list[str]) -> None:
    asyncio.run(go())
'''
                _run_jvm_case(
                    self,
                    source,
                    [
                        "TLS:hello",
                        "can_eof_tls False",
                        "has_ssl_obj True",
                        "wrong_host_rejected True",
                        "OK",
                        "UPGRADED:secret",
                    ],
                    jvm_args=cert.jvm_args,
                )

    def test_stream_parity_aiter_writelines_write_eof_and_weather_builtin(
        self,
    ) -> None:
        class _Lines(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                data = self.rfile.read()
                self.wfile.write(data)
                self.wfile.flush()

        with _tcp_server(_Lines) as port:
            source = f'''\
import asyncio


async def go() -> None:
    r, w = await asyncio.open_connection("127.0.0.1", {port})
    print("can_eof", w.can_write_eof())
    print("closing_before", w.is_closing())
    w.writelines([b"one\\n", b"two\\n"])
    w.write_eof()
    lines: list[str] = []
    async for line in r:
        lines.append(line.decode("utf-8").strip())
    print("lines", ",".join(lines))
    print("at_eof", r.at_eof())
    print("has_peer", w.get_extra_info("peername") is not None)
    w.close()
    print("closing_after", w.is_closing())
    await w.wait_closed()


def main(args: list[str]) -> None:
    asyncio.run(go())
'''
            _run_jvm_case(
                self,
                source,
                [
                    "can_eof True",
                    "closing_before False",
                    "lines one,two",
                    "at_eof True",
                    "has_peer True",
                    "closing_after True",
                ],
            )

        # Verify templates/weather_builtin http_client.py compiles and works unchanged.
        weather_src = (
            Path(__file__).resolve().parents[1]
            / "templates"
            / "weather_builtin"
            / "src"
            / "__PACKAGE__"
            / "http_client.py"
        ).read_text(encoding="utf-8")

        class _JsonHttp(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                while True:
                    line = self.rfile.readline()
                    if not line or line == b"\r\n":
                        break
                body = b'{"temp": 21}'
                self.wfile.write(
                    b"HTTP/1.1 200 OK\r\n"
                    b"Content-Type: application/json\r\n"
                    + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                    + body
                )
                self.wfile.flush()

        with _tcp_server(_JsonHttp) as http_port:
            main_src = f'''\
import asyncio
import http_client


async def go() -> None:
    data = await http_client.fetch_json("http://127.0.0.1:{http_port}/weather")
    print("temp", data["temp"])


def main(args: list[str]) -> None:
    asyncio.run(go())
'''
            _run_jvm_case(
                self,
                {"Main.py": main_src, "http_client.py": weather_src},
                ["temp 21"],
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
