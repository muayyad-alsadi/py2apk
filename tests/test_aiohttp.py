"""Tests for the packaged ``aiohttp`` client on the JVM and host CPython."""

from __future__ import annotations

import ast
import base64
import gzip
import hashlib
import select
import socket
import socketserver
import ssl
import struct
import subprocess
import sys
import threading
import time
import unittest
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from _compile_helpers import (
    _compiled_with_stdlib_outputs,
    _host_module_output,
    _run_jvm_case,
    _serving,
    _temp_tls_cert,
)
from test_python_idioms import _run_program

from Py2APK.compiler_j import JasminCompilerError


def _host_aiohttp_output(source: str) -> str | None:
    return _host_module_output("aiohttp", source, fail_on_error=True)


def _read_chunked_request(sock: socket.socket, rest: bytes) -> bytes:
    buf = rest
    out = bytearray()
    while True:
        while b"\r\n" not in buf:
            c = sock.recv(4096)
            if not c:
                break
            buf += c
        sz_line, buf = buf.split(b"\r\n", 1)
        sz = int(sz_line.split(b";", 1)[0].strip(), 16)
        if sz == 0:
            break
        while len(buf) < sz + 2:
            c = sock.recv(4096)
            if not c:
                break
            buf += c
        out.extend(buf[:sz])
        buf = buf[sz + 2 :]
    return bytes(out)


def _send_ws(
    sock: socket.socket, opcode: int, payload: bytes, *, fin: bool = True
) -> None:
    b0 = (0x80 if fin else 0x00) | opcode
    n = len(payload)
    if n < 126:
        hdr = bytes([b0, n])
    elif n <= 65535:
        hdr = bytes([b0, 126]) + struct.pack("!H", n)
    else:
        hdr = bytes([b0, 127]) + struct.pack("!Q", n)
    sock.sendall(hdr + payload)


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    out = bytearray()
    while len(out) < n:
        c = sock.recv(n - len(out))
        if not c:
            raise EOFError
        out.extend(c)
    return bytes(out)


def _recv_ws(sock: socket.socket) -> tuple[int, bytes]:
    b0, b1 = _recv_exact(sock, 2)
    opcode = b0 & 0x0F
    masked = (b1 & 0x80) != 0
    plen = b1 & 0x7F
    if plen == 126:
        plen = struct.unpack("!H", _recv_exact(sock, 2))[0]
    elif plen == 127:
        plen = struct.unpack("!Q", _recv_exact(sock, 8))[0]
    mask = _recv_exact(sock, 4) if masked else b""
    data = _recv_exact(sock, plen) if plen > 0 else b""
    if masked:
        data = bytes(data[i] ^ mask[i & 3] for i in range(plen))
    return opcode, data


def _handle_ws_conn(sock: socket.socket) -> None:
    ws_guid = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
    raw = b""
    while b"\r\n\r\n" not in raw:
        c = sock.recv(4096)
        if not c:
            return
        raw += c
    lines = raw.decode("utf-8").split("\r\n")
    path = lines[0].split(" ")[1]
    hdrs: dict[str, str] = {}
    for ln in lines[1:]:
        if ":" in ln:
            k, v = ln.split(":", 1)
            hdrs[k.strip().lower()] = v.strip()
    if path == "/bad-status":
        sock.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
        return
    if path == "/bad-accept":
        sock.sendall(
            b"HTTP/1.1 101 Switching Protocols\r\n"
            b"Upgrade: websocket\r\nConnection: Upgrade\r\n"
            b"Sec-WebSocket-Accept: wrong==\r\n\r\n"
        )
        return
    key = hdrs["sec-websocket-key"]
    accept = base64.b64encode(
        hashlib.sha1((key + ws_guid).encode("ascii")).digest()  # noqa: S324
    ).decode("ascii")
    proto_hdr = ""
    if "sec-websocket-protocol" in hdrs:
        proto = hdrs["sec-websocket-protocol"].split(",")[0].strip()
        proto_hdr = f"Sec-WebSocket-Protocol: {proto}\r\n"
    sock.sendall(
        (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n{proto_hdr}\r\n"
        ).encode("ascii")
    )
    if path == "/bad-utf8":
        _send_ws(sock, 1, b"\xff\xfe")
        return
    if path == "/frag":
        _send_ws(sock, 1, b"hel", fin=False)
        _send_ws(sock, 9, b"ping1", fin=True)
        _send_ws(sock, 0, b"lo!", fin=True)
        op, p = _recv_ws(sock)
        if op == 10 and p == b"ping1":
            _send_ws(sock, 1, b"pong-ok")
        _send_ws(sock, 8, struct.pack("!H", 1000))
        return
    while True:
        try:
            op, payload = _recv_ws(sock)
        except EOFError:
            return
        if op == 8:
            close_p = payload[:2] if len(payload) >= 2 else struct.pack("!H", 1000)
            _send_ws(sock, 8, close_p)
            return
        if op == 9:
            _send_ws(sock, 10, payload)
        elif op == 1:
            _send_ws(sock, 1, b"echo:" + payload)
        elif op == 2:
            _send_ws(sock, 2, b"bin:" + payload)


class AiohttpTests(unittest.TestCase):
    def test_public_names_exist_in_host_aiohttp(self) -> None:
        probe = subprocess.run(
            [sys.executable, "-c", "import aiohttp"],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode != 0:
            self.skipTest("host aiohttp is not installed")
        stdlib_file = Path(__file__).resolve().parent.parent / "Py2APK" / "stdlib" / "aiohttp.py"
        tree = ast.parse(stdlib_file.read_text(encoding="utf-8"))
        public_names: list[str] = []
        for node in tree.body:
            if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                if not node.name.startswith("_"):
                    public_names.append(node.name)
            elif isinstance(node, ast.Assign):
                public_names.extend(
                    target.id
                    for target in node.targets
                    if isinstance(target, ast.Name) and not target.id.startswith("_")
                )
        self.assertIn("request", public_names)
        self.assertIn("ClientSession", public_names)
        for forbidden in ("get", "post", "put", "delete", "head", "options", "patch"):
            self.assertNotIn(forbidden, public_names)
        check = subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-c",
                "import aiohttp, sys; missing = [n for n in sys.argv[1:] if not hasattr(aiohttp, n)]; print(','.join(missing))",
                *public_names,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(check.stdout.strip(), "", f"missing in host aiohttp: {check.stdout}")

    def test_compile_rejects_await_request_and_module_verbs(self) -> None:
        bad_cases = [
            (
                "import asyncio\nimport aiohttp\n"
                "async def run() -> None:\n"
                '    await aiohttp.request("GET", "http://127.0.0.1/")\n',
                "await requires a Promise or Future",
            ),
            (
                "import asyncio\nimport aiohttp\n"
                "async def run() -> None:\n"
                '    aiohttp.get("http://127.0.0.1/")\n',
                "unknown",
            ),
            (
                "import asyncio\nimport aiohttp\n"
                "async def run() -> None:\n"
                '    aiohttp.post("http://127.0.0.1/")\n',
                "unknown",
            ),
        ]
        for source, pattern in bad_cases:
            with self.assertRaisesRegex(JasminCompilerError, pattern):
                _compiled_with_stdlib_outputs(source)

    def test_goal_example_and_session_basics_match_cpython(self) -> None:
        with _serving() as server:
            base = f"http://127.0.0.1:{server.port}"
            source = f'''\
import asyncio
import aiohttp

async def run() -> None:
    base = "{base}"
    async with aiohttp.request("GET", base + "/httpbin/get", params={{"q": "test"}}) as resp:
        data = await resp.json()
        print("GET:", data["args"]["q"])

    async with aiohttp.ClientSession() as session:
        async with session.post(base + "/httpbin/post", json={{"key": "value"}}) as resp:
            result = await resp.json()
            print("POST:", result["json"]["key"])
        resp = await session.get(base + "/httpbin/get")
        print("STATUS:", resp.status)
        resp.release()

    async with aiohttp.ClientSession(headers={{"X-Test": "session"}}) as s:
        async with s.get(base + "/dup") as r:
            print("GETALL:", r.headers.getall("x-dup"))
        async with s.get(base + "/lines") as r:
            first = await r.content.read(5)
            rest = await r.content.readline()
            chunks: list[str] = []
            async for ch in r.content.iter_chunked(3):
                chunks.append(ch.decode("utf-8"))
            print("CONTENT:", first.decode("utf-8"), rest.decode("utf-8").strip(), len(chunks))
        async with s.get(base + "/lines") as r:
            any_chunks: list[str] = []
            async for ch in r.content.iter_any():
                any_chunks.append(ch.decode("utf-8"))
            print("ANY:", len(any_chunks) >= 1)

def main(args: list[str]) -> None:
    asyncio.run(run())
'''
            jvm_out = _run_program(self, source)
            expected = (
                "GET: test\n"
                "POST: value\n"
                "STATUS: 200\n"
                "GETALL: ['a', 'b']\n"
                "CONTENT: line1  4\n"
                "ANY: True\n"
            )
            self.assertEqual(jvm_out, expected)
            host_out = _host_aiohttp_output(source)
            if host_out is not None:
                self.assertEqual(host_out, expected)

    def test_gather_concurrency_and_semaphore(self) -> None:
        with _serving() as server:
            base = f"http://127.0.0.1:{server.port}"
            source = f'''\
import asyncio
import aiohttp

async def run() -> None:
    base = "{base}"
    async with aiohttp.ClientSession() as session:
        r1, r2 = await asyncio.gather(
            session.get(base + "/barrier"),
            session.get(base + "/barrier"),
        )
        t1 = await r1.text()
        t2 = await r2.text()
        print("GATHER2:", t1, t2)

        calls = [session.get(base + "/barrier"), session.get(base + "/barrier")]
        rs = await asyncio.gather(*calls)
        print("GATHERSTAR:", await rs[0].text(), await rs[1].text())

        sem = asyncio.Semaphore(2)
        async with sem, session.get(base + "/echo") as resp:
            print("SEM:", resp.status)

def main(args: list[str]) -> None:
    asyncio.run(run())
'''
            jvm_out = _run_program(self, source)
            expected = (
                "GATHER2: both both\n"
                "GATHERSTAR: both both\n"
                "SEM: 200\n"
            )
            self.assertEqual(jvm_out, expected)
            host_out = _host_aiohttp_output(source)
            if host_out is not None:
                self.assertEqual(host_out, expected)

    def test_errors_table(self) -> None:
        with _serving() as server:
            base = f"http://127.0.0.1:{server.port}"
            source = f'''\
import asyncio
import aiohttp

async def run() -> None:
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get("http://127.0.0.1:1/") as r:
                print("refused-unexpected", r.status)
        except aiohttp.ClientConnectorError:
            print("refused", "ClientConnectorError")
        try:
            async with session.get("http://nonexistent.invalid/") as r:
                print("dns-unexpected", r.status)
        except aiohttp.ClientConnectorDNSError:
            print("dns", "ClientConnectorDNSError")
        try:
            async with session.get("https://127.0.0.1:{server.port}/echo") as r:
                print("tls-unexpected", r.status)
        except aiohttp.ClientSSLError:
            print("tls", "ClientSSLError")
        try:
            async with session.get("{base}/close") as r:
                print("close-unexpected", r.status)
        except aiohttp.ServerDisconnectedError:
            print("close", "ServerDisconnectedError")
        try:
            async with session.get("{base}/cut") as r:
                print("cut-unexpected", await r.read())
        except aiohttp.ClientPayloadError:
            print("cut", "ClientPayloadError")
        try:
            async with session.get("nohost") as r:
                print("nohost-unexpected", r.status)
        except aiohttp.InvalidURL:
            print("nohost", "InvalidURL")
        try:
            async with session.get("http://") as r:
                print("emptyhost-unexpected", r.status)
        except aiohttp.InvalidURL:
            print("emptyhost", "InvalidURL")
        try:
            async with session.get("ftp://example.com/") as r:
                print("ftp-unexpected", r.status)
        except aiohttp.NonHttpUrlClientError:
            print("ftp", "NonHttpUrlClientError")

def main(args: list[str]) -> None:
    asyncio.run(run())
'''
            jvm_out = _run_program(self, source)
            expected = (
                "refused ClientConnectorError\n"
                "dns ClientConnectorDNSError\n"
                "tls ClientSSLError\n"
                "close ServerDisconnectedError\n"
                "cut ClientPayloadError\n"
                "nohost InvalidURL\n"
                "emptyhost InvalidURL\n"
                "ftp NonHttpUrlClientError\n"
            )
            self.assertEqual(jvm_out, expected)
            host_out = _host_aiohttp_output(source)
            if host_out is not None:
                self.assertEqual(host_out, expected)

    def test_redirects_table_and_limit_ten(self) -> None:
        with _serving() as server, _serving() as other:
            base = f"http://127.0.0.1:{server.port}"
            source = f'''\
import asyncio
import aiohttp

async def run() -> None:
    base = "{base}"
    async with aiohttp.ClientSession() as session:
        async with session.post(base + "/go/301/echo", data="p") as r:
            print("301-post", await r.text(), len(r.history), r.history[0].status)
        async with session.put(base + "/go/301/echo", data="q") as r:
            print("301-put", await r.text())
        async with session.post(base + "/go/302/echo", data="p") as r:
            print("302-post", await r.text())
        async with session.put(base + "/go/302/echo", data="q") as r:
            print("302-put", await r.text())
        async with session.delete(base + "/go/302/echo", data="d") as r:
            print("302-del", await r.text())
        async with session.post(base + "/go/303/echo", data="p") as r:
            print("303-post", await r.text())
        async with session.put(base + "/go/303/echo", data="q") as r:
            print("303-put", await r.text())
        async with session.delete(base + "/go/303/echo", data="d") as r:
            print("303-del", await r.text())
        async with session.post(base + "/go/307/echo", data="p") as r:
            print("307-post", await r.text())
        async with session.put(base + "/go/307/echo", data="q") as r:
            print("307-put", await r.text())
        async with session.head(base + "/go/302/echo") as r:
            print("head-default", r.status)
        async with session.get(base + "/goabs/302/{other.port}", headers={{"Authorization": "Bearer sec"}}) as r:
            print("strip-auth", await r.text())
        try:
            async with session.get(base + "/loop") as r:
                print("loop-unexpected", r.status)
        except aiohttp.TooManyRedirects:
            print("loop", "TooManyRedirects")

def main(args: list[str]) -> None:
    asyncio.run(run())
'''
            jvm_out = _run_program(self, source)
            expected = (
                "301-post GET|/echo|-|-| 1 301\n"
                "301-put PUT|/echo|-|-|q\n"
                "302-post GET|/echo|-|-|\n"
                "302-put PUT|/echo|-|-|q\n"
                "302-del DELETE|/echo|-|-|d\n"
                "303-post GET|/echo|-|-|\n"
                "303-put GET|/echo|-|-|\n"
                "303-del GET|/echo|-|-|\n"
                "307-post POST|/echo|-|-|p\n"
                "307-put PUT|/echo|-|-|q\n"
                "head-default 302\n"
                "strip-auth GET|/echo|-|-|\n"
                "loop TooManyRedirects\n"
            )
            self.assertEqual(jvm_out, expected)
            self.assertEqual(server.hits("/loop"), 11)
            host_out = _host_aiohttp_output(source)
            if host_out is not None:
                self.assertEqual(host_out, expected)

    def test_timeouts_and_json_and_status(self) -> None:
        with _serving() as server:
            base = f"http://127.0.0.1:{server.port}"
            source = f'''\
import asyncio
import aiohttp

async def run() -> None:
    base = "{base}"
    try:
        aiohttp.ClientSession(timeout=5)
    except ValueError:
        print("bad-timeout", "ValueError")

    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(base + "/slow", timeout=aiohttp.ClientTimeout(total=0.4)) as r:
                print("slow-unexpected", r.status)
        except asyncio.TimeoutError:
            print("slow", "TimeoutError")
        try:
            async with session.get(base + "/trickle", timeout=aiohttp.ClientTimeout(total=0.4)) as r:
                print("trickle-unexpected", await r.text())
        except asyncio.TimeoutError:
            print("trickle", "TimeoutError")
        try:
            async with session.get(base + "/slowgo/3", timeout=aiohttp.ClientTimeout(total=0.45)) as r:
                print("slowgo-unexpected", r.status)
        except asyncio.TimeoutError:
            print("slowgo", "TimeoutError")
        async with session.get(base + "/delay/200", timeout=aiohttp.ClientTimeout(total=0)) as r:
            print("zero-total", r.status, await r.text())
        try:
            async with session.get(base + "/slow", timeout=aiohttp.ClientTimeout(sock_read=0.3)) as r:
                print("sockread-unexpected", r.status)
        except aiohttp.SocketTimeoutError:
            print("sockread", "SocketTimeoutError")

        async with session.get(base + "/status/404") as r:
            try:
                r.raise_for_status()
            except aiohttp.ClientResponseError as err:
                print("raise-resp", err.status)
        async with session.get(base + "/json-problem") as r:
            val = await r.json()
            print("problem-json", val["title"])
        async with session.get(base + "/json-empty") as r:
            val = await r.json()
            print("empty-json", val is None)
        async with session.get(base + "/html") as r:
            try:
                await r.json()
            except aiohttp.ContentTypeError:
                print("html-json", "ContentTypeError")
        async with session.get(base + "/no-ctype") as r:
            print("no-ctype", r.content_type)
            try:
                await r.json()
            except aiohttp.ContentTypeError:
                print("no-ctype-json", "ContentTypeError")
            val = await r.json(content_type=None)
            print("no-ctype-skip", val["a"])

    async with aiohttp.ClientSession(raise_for_status=True) as s2:
        try:
            async with s2.get(base + "/status/500") as r:
                print("sess-raise-unexpected", r.status)
        except aiohttp.ClientResponseError as err:
            print("sess-raise", err.status)

def main(args: list[str]) -> None:
    asyncio.run(run())
'''
            jvm_out = _run_program(self, source)
            expected = (
                "bad-timeout ValueError\n"
                "slow TimeoutError\n"
                "trickle TimeoutError\n"
                "slowgo TimeoutError\n"
                "zero-total 200 ok\n"
                "sockread SocketTimeoutError\n"
                "raise-resp 404\n"
                "problem-json oops\n"
                "empty-json True\n"
                "html-json ContentTypeError\n"
                "no-ctype application/octet-stream\n"
                "no-ctype-json ContentTypeError\n"
                "no-ctype-skip 1\n"
                "sess-raise 500\n"
            )
            self.assertEqual(jvm_out, expected)
            host_out = _host_aiohttp_output(source)
            if host_out is not None:
                self.assertEqual(host_out, expected)

    def test_cookies_auth_formdata_baseurl_proxy_and_lifecycle(self) -> None:
        with _serving() as server, _serving() as proxy:
            localhost_base = f"http://localhost:{server.port}"
            ip_base = f"http://127.0.0.1:{server.port}"
            proxy_url = f"http://127.0.0.1:{proxy.port}"
            source = f'''\
import asyncio
import aiohttp

async def run() -> None:
    async with aiohttp.ClientSession() as s:
        async with s.get("{localhost_base}/login") as r:
            _ = await r.text()
        async with s.get("{localhost_base}/cookies") as r:
            print("localhost-cookies", await r.text())
        async with s.get("{ip_base}/login") as r:
            _ = await r.text()
        async with s.get("{ip_base}/cookies") as r:
            print("ip-cookies", await r.text())

    async with aiohttp.ClientSession(base_url="{ip_base}", auth=aiohttp.BasicAuth("u", "p")) as s:
        async with s.get("/echo") as r:
            print("auth-base", await r.text())
        form = aiohttp.FormData()
        form.add_field("note", "hello")
        form.add_field("up", b"filedata", filename="f.txt", content_type="text/plain")
        async with s.post("/multipart", data=form) as r:
            txt = await r.text()
            print("formdata", txt.startswith("True|"), "f.txt" in txt, "filedata" in txt, "hello" in txt)
        async with s.get("/echo", proxy="{proxy_url}") as r:
            txt = await r.text()
            print("proxy", txt.startswith("PROXY|GET|"))
        try:
            async with s.post("/echo", data="a", json={{"b": 1}}) as r:
                print("both-unexpected", r.status)
        except ValueError:
            print("data-and-json", "ValueError")

    held = aiohttp.ClientSession()
    try:
        async with held:
            raise ValueError("boom")
    except ValueError:
        print("exc-closed", held.closed)
    try:
        async with held.get("{ip_base}/echo") as r:
            print("closed-unexpected", r.status)
    except RuntimeError:
        print("closed-err", "RuntimeError")

def main(args: list[str]) -> None:
    asyncio.run(run())
'''
            jvm_out = _run_program(self, source)
            expected = (
                "localhost-cookies sid=abc; tok=xyz\n"
                "ip-cookies -\n"
                "auth-base GET|/echo|-|Basic dTpw|\n"
                "formdata True True True True\n"
                "proxy True\n"
                "data-and-json ValueError\n"
                "exc-closed True\n"
                "closed-err RuntimeError\n"
            )
            self.assertEqual(jvm_out, expected)
            host_out = _host_aiohttp_output(source)
            if host_out is not None:
                self.assertEqual(host_out, expected)

    def test_pool_thread_count_stays_within_ceiling(self) -> None:
        with _serving() as server:
            base = f"http://127.0.0.1:{server.port}"
            source = f'''\
import asyncio
import aiohttp
from java.lang import Thread

def count_pool_threads() -> int:
    threads = Thread.getAllStackTraces().keySet().toArray()
    count = 0
    for item in threads:
        name = str(item)
        if "py2apk-" in name and "py2apk-reaper" not in name:
            count += 1
    return count

async def fetch(session: aiohttp.ClientSession, url: str) -> int:
    async with session.get(url) as resp:
        return resp.status

async def batch(n: int) -> None:
    async with aiohttp.ClientSession() as session:
        calls = [fetch(session, "{base}/delay/30") for _ in range(n)]
        codes = await asyncio.gather(*calls)
        pool = count_pool_threads()
        print(f"n={{n}} ok={{len(codes)}} pool={{pool}} within={{1 <= pool <= 16}}")

async def run() -> None:
    await batch(1)
    await batch(10)
    await batch(100)

def main(args: list[str]) -> None:
    asyncio.run(run())
'''
            jvm_out = _run_program(self, source)
            lines = jvm_out.strip().splitlines()
            self.assertEqual(len(lines), 3, jvm_out)
            for expected_n, line in zip((1, 10, 100), lines, strict=True):
                self.assertIn(f"n={expected_n} ok={expected_n}", line)
                self.assertIn("within=True", line)


    def test_io_pool_60_barrier_and_total_timeout_stops_blocked_read(self) -> None:
        gate_lock = threading.Lock()
        gate_open = threading.Event()
        opened = [0]

        class _BarrierHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass

            def do_GET(self) -> None:
                if self.path == "/barrier":
                    with gate_lock:
                        opened[0] += 1
                        if opened[0] >= 60:
                            gate_open.set()
                    if not gate_open.wait(timeout=15.0):
                        self.send_response(500)
                        self.end_headers()
                        return
                    body = b"ok"
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path == "/hang":
                    self.send_response(200)
                    self.send_header("Content-Length", "100")
                    self.end_headers()
                    self.wfile.write(b"abc")
                    self.wfile.flush()
                    time.sleep(2.0)
                    return
                self.send_response(404)
                self.end_headers()

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _BarrierHandler)
        srv.daemon_threads = True
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            source = f'''\
import asyncio
import aiohttp

async def fetch(session: aiohttp.ClientSession, url: str) -> int:
    async with session.get(url) as resp:
        return resp.status

async def run() -> None:
    async with aiohttp.ClientSession() as session:
        calls = [fetch(session, "{base}/barrier") for _ in range(100)]
        codes = await asyncio.gather(*calls)
        ok_count = 0
        for c in codes:
            if c == 200:
                ok_count += 1
        print(f"barrier={{ok_count}}")
        timed = False
        try:
            async with session.get(
                "{base}/hang",
                timeout=aiohttp.ClientTimeout(total=0.15),
            ) as resp:
                _ = await resp.read()
        except asyncio.TimeoutError:
            timed = True
        print(f"hang_timeout={{timed}}")

def main(args: list[str]) -> None:
    asyncio.run(run())
'''
            jvm_out = _run_program(self, source)
            self.assertEqual(
                jvm_out.strip().splitlines(),
                ["barrier=100", "hang_timeout=True"],
            )
        finally:
            srv.shutdown()
            srv.server_close()

    def test_cancel_before_the_job_starts_sends_nothing(self) -> None:
        paths: list[str] = []

        class _Record(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass

            def do_POST(self) -> None:
                paths.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

        with ThreadingHTTPServer(("127.0.0.1", 0), _Record) as srv:
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            source = f'''\
import asyncio
import time
import aiohttp


def busy() -> int:
    time.sleep(1)
    return 1


async def job() -> int:
    return await asyncio.to_thread(busy)


async def post(url: str) -> None:
    async with aiohttp.ClientSession() as s:
        async with s.post(url, data=b"pay") as r:
            print("status", r.status)


async def go() -> None:
    url = "http://127.0.0.1:{srv.server_address[1]}"
    ts = [asyncio.create_task(job()) for _ in range(64)]
    await asyncio.sleep(0.2)
    t = asyncio.create_task(post(url + "/cancelled"))
    await asyncio.sleep(0.2)
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        print("cancelled")
    for x in ts:
        await x
    await post(url + "/later")


def main(args: list[str]) -> None:
    asyncio.run(go())
'''
            out = _run_program(self, source)
            srv.shutdown()
        self.assertEqual(out.splitlines(), ["cancelled", "status 200"])
        self.assertEqual(paths, ["/later"])

    def test_slow_disconnect_does_not_stop_the_timer(self) -> None:
        class _Stall(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass

            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Length", "100")
                self.end_headers()
                self.wfile.write(b"abcd")
                self.wfile.flush()
                time.sleep(6.0)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), _Stall)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        source = f'''\
import asyncio
import time
import aiohttp


def busy() -> int:
    time.sleep(2)
    return 1


async def io() -> None:
    await asyncio.to_thread(busy)
    print("job of 2 s")


async def tick() -> None:
    await asyncio.sleep(0.6)
    print("sleep of 0.6 s")


async def get(url: str) -> None:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=6.0)) as s:
        async with s.get(url) as r:
            _ = await r.read()
            print("status", r.status)


async def go() -> None:
    k = asyncio.create_task(tick())
    j = asyncio.create_task(io())
    try:
        await asyncio.wait_for(get("http://127.0.0.1:{srv.server_address[1]}/x"), 0.3)
    except TimeoutError:
        print("timeout")
    await k
    await j


def main(args: list[str]) -> None:
    asyncio.run(go())
'''
        try:
            out = _run_program(self, source)
        finally:
            srv.shutdown()
            srv.socket.close()
        self.assertEqual(
            out.splitlines(), ["timeout", "sleep of 0.6 s", "job of 2 s"]
        )

    def test_nio_http11_hardening_streaming_and_gzip_deflate(self) -> None:
        large_plain = b"hello-stream-nio-" * 4000
        large_gzip = gzip.compress(large_plain)
        large_zlib = zlib.compress(large_plain)
        raw_comp = zlib.compressobj(wbits=-15)
        large_raw_deflate = raw_comp.compress(large_plain) + raw_comp.flush()
        canned: dict[str, bytes] = {
            "/100": (
                b"HTTP/1.1 100 Continue\r\n\r\n"
                b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\nConnection: close\r\n\r\ndone"
            ),
            "/204": b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n",
            "/head": b"HTTP/1.1 200 OK\r\nContent-Length: 999\r\nConnection: close\r\n\r\n",
            "/chunked": (
                b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n"
                b"5;ext=1\r\nhello\r\n6;foo=bar\r\n world\r\n0\r\nX-Trailer: yes\r\n\r\n"
            ),
            "/bad-both": (
                b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n"
                b"Transfer-Encoding: chunked\r\nConnection: close\r\n\r\n0\r\n\r\n"
            ),
            "/bad-cl": (
                b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n"
                b"Content-Length: 6\r\nConnection: close\r\n\r\nhello"
            ),
            "/cut": b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\nConnection: close\r\n\r\nabc",
            "/lines": (
                b"HTTP/1.1 200 OK\r\nContent-Length: 15\r\nConnection: close\r\n\r\n"
                b"aa\nbb\ncc|dd\nee\n"
            ),
            "/gzip": (
                b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\n"
                + f"Content-Length: {len(large_gzip)}\r\nConnection: close\r\n\r\n".encode()
                + large_gzip
            ),
            "/deflate": (
                b"HTTP/1.1 200 OK\r\nContent-Encoding: deflate\r\n"
                + f"Content-Length: {len(large_zlib)}\r\nConnection: close\r\n\r\n".encode()
                + large_zlib
            ),
            "/raw-deflate": (
                b"HTTP/1.1 200 OK\r\nContent-Encoding: deflate\r\n"
                + f"Content-Length: {len(large_raw_deflate)}\r\nConnection: close\r\n\r\n".encode()
                + large_raw_deflate
            ),
        }

        class _RawHandler(socketserver.BaseRequestHandler):
            def handle(self) -> None:
                sock = self.request
                data = b""
                while b"\r\n\r\n" not in data:
                    chunk = sock.recv(4096)
                    if not chunk:
                        return
                    data += chunk
                head, rest = data.split(b"\r\n\r\n", 1)
                path = head.split(b"\r\n", 1)[0].decode("ascii").split(" ")[1]
                if path in canned:
                    sock.sendall(canned[path])
                    return
                if path == "/upload":
                    body = _read_chunked_request(sock, rest)
                    sock.sendall(
                        b"HTTP/1.1 200 OK\r\n"
                        + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode()
                        + body
                    )

        class _Srv(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        with _Srv(("127.0.0.1", 0), _RawHandler) as srv:
            port = srv.server_address[1]
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            source = f'''\
import asyncio
from collections.abc import AsyncIterator
import aiohttp


async def gen_chunks() -> AsyncIterator[bytes]:
    yield b"alpha-"
    await asyncio.sleep(0.01)
    yield b"beta"


async def go() -> None:
    base = "http://127.0.0.1:{port}"
    async with aiohttp.ClientSession() as s:
        async with s.get(base + "/100") as r:
            print("100", r.status, await r.text())
        async with s.get(base + "/204") as r:
            print("204", r.status, len(await r.read()))
        async with s.head(base + "/head") as r:
            print("head", r.status, len(await r.read()))
        async with s.get(base + "/chunked") as r:
            print("chunked", await r.text())
        bad_both = False
        try:
            async with s.get(base + "/bad-both") as r:
                _ = await r.read()
        except aiohttp.ClientPayloadError:
            bad_both = True
        print("bad_both", bad_both)
        bad_cl = False
        try:
            async with s.get(base + "/bad-cl") as r:
                _ = await r.read()
        except aiohttp.ClientPayloadError:
            bad_cl = True
        print("bad_cl", bad_cl)
        cut_err = False
        try:
            async with s.get(base + "/cut") as r:
                _ = await r.read()
        except aiohttp.ClientPayloadError:
            cut_err = True
        print("cut", cut_err)
        crlf_err = False
        try:
            async with s.get(base + "/100", headers={{"X-Bad": "a\\r\\nb"}}) as r:
                _ = await r.read()
        except ValueError:
            crlf_err = True
        print("crlf", crlf_err)
        async with s.get(base + "/lines") as r:
            l1 = await r.content.readline()
            l2 = await r.content.readexactly(3)
            l3 = await r.content.readuntil(b"|")
            rest: list[str] = []
            async for line in r.content:
                rest.append(line.decode("utf-8").strip())
            print("stream", l1.decode("utf-8").strip(), l2.decode("utf-8").strip(), l3.decode("utf-8"), ",".join(rest), r.content.at_eof())
        async with s.get(base + "/gzip") as r:
            gdata = await r.read()
            print("gzip", len(gdata))
        async with s.get(base + "/deflate") as r:
            ddata = await r.read()
            print("deflate", len(ddata))
        async with s.get(base + "/raw-deflate") as r:
            rdata = await r.read()
            print("raw_deflate", len(rdata))
        # Unread body after release raises ClientConnectionError.
        async with s.get(base + "/lines") as r:
            pass
        after_rel = False
        try:
            _ = await r.read()
        except aiohttp.ClientConnectionError:
            after_rel = True
        print("after_rel", after_rel)
        async with s.post(base + "/upload", data=gen_chunks()) as r:
            print("upload", await r.text())


def main(args: list[str]) -> None:
    asyncio.run(go())
'''
            _run_jvm_case(
                self,
                source,
                [
                    "100 200 done",
                    "204 204 0",
                    "head 200 0",
                    "chunked hello world",
                    "bad_both True",
                    "bad_cl True",
                    "cut True",
                    "crlf True",
                    "stream aa bb cc| dd,ee True",
                    f"gzip {len(large_plain)}",
                    f"deflate {len(large_plain)}",
                    f"raw_deflate {len(large_plain)}",
                    "after_rel True",
                    "upload alpha-beta",
                ],
                timeout=30,
            )

    def test_connector_keepalive_stale_retry_and_https_connect_proxy(
        self,
    ) -> None:
        conn_count = 0
        lock = threading.Lock()

        class _KeepAliveHandler(socketserver.BaseRequestHandler):
            def handle(self) -> None:
                nonlocal conn_count
                with lock:
                    conn_count += 1
                    cid = conn_count
                sock = self.request
                reqs = 0
                while True:
                    data = b""
                    while b"\r\n\r\n" not in data:
                        c = sock.recv(4096)
                        if not c:
                            return
                        data += c
                    first = data.split(b"\r\n", 1)[0].decode("ascii")
                    path = first.split(" ")[1]
                    reqs += 1
                    body = f"c={cid},r={reqs}".encode()
                    sock.sendall(
                        b"HTTP/1.1 200 OK\r\n"
                        + f"Content-Length: {len(body)}\r\nConnection: keep-alive\r\n\r\n".encode()
                        + body
                    )
                    if path == "/close-after":
                        # Close right after sending so next reuse sees stale EOF!
                        time.sleep(0.05)
                        return

        class _ConnectProxyHandler(socketserver.BaseRequestHandler):
            def handle(self) -> None:
                sock = self.request
                data = b""
                while b"\r\n\r\n" not in data:
                    c = sock.recv(4096)
                    if not c:
                        return
                    data += c
                first = data.split(b"\r\n", 1)[0].decode("ascii")
                target = first.split(" ")[1]
                thost, tport = target.split(":")
                upstream = socket.create_connection((thost, int(tport)), timeout=5)
                sock.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                try:
                    while True:
                        rlist, _, _ = select.select([sock, upstream], [], [], 5.0)
                        if not rlist:
                            break
                        for s_in in rlist:
                            chunk = s_in.recv(8192)
                            if not chunk:
                                return
                            if s_in is sock:
                                upstream.sendall(chunk)
                            else:
                                sock.sendall(chunk)
                finally:
                    upstream.close()

        class _TlsTarget(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                body = b"via-connect-tls"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                pass

        class _Srv(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        with _temp_tls_cert() as cert:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(str(cert.cert_pem), str(cert.key_pem))
            tls_srv = ThreadingHTTPServer(("127.0.0.1", 0), _TlsTarget)
            tls_srv.daemon_threads = True
            tls_srv.socket = ctx.wrap_socket(tls_srv.socket, server_side=True)
            tls_port = tls_srv.server_address[1]
            threading.Thread(target=tls_srv.serve_forever, daemon=True).start()
            try:
                with _Srv(("127.0.0.1", 0), _KeepAliveHandler) as ka_srv, _Srv(
                    ("127.0.0.1", 0), _ConnectProxyHandler
                ) as px_srv:
                    ka_port = ka_srv.server_address[1]
                    px_port = px_srv.server_address[1]
                    threading.Thread(
                        target=ka_srv.serve_forever, daemon=True
                    ).start()
                    threading.Thread(
                        target=px_srv.serve_forever, daemon=True
                    ).start()
                    source = f'''\
import asyncio
import aiohttp


async def go() -> None:
    ka = "http://127.0.0.1:{ka_port}"
    async with aiohttp.ClientSession() as s:
        async with s.get(ka + "/one") as r:
            print("ka1", await r.text())
        async with s.get(ka + "/close-after") as r:
            print("ka2", await r.text())
        await asyncio.sleep(0.15)
        # Idle socket was evicted by Selector or retried once on GET:
        async with s.get(ka + "/three") as r:
            print("ka3", await r.text())
        async with s.get(
            "https://localhost:{tls_port}/",
            proxy="http://127.0.0.1:{px_port}",
        ) as r:
            print("proxy_tls", await r.text())


def main(args: list[str]) -> None:
    asyncio.run(go())
'''
                    _run_jvm_case(
                        self,
                        source,
                        [
                            "ka1 c=1,r=1",
                            "ka2 c=1,r=2",
                            "ka3 c=2,r=1",
                            "proxy_tls via-connect-tls",
                        ],
                        jvm_args=cert.jvm_args,
                        timeout=30,
                    )
            finally:
                tls_srv.shutdown()
                tls_srv.server_close()

    def test_websocket_ws_and_wss_protocol(self) -> None:
        with _temp_tls_cert() as cert:
            tls_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            tls_ctx.load_cert_chain(str(cert.cert_pem), str(cert.key_pem))

            class _PlainWs(socketserver.BaseRequestHandler):
                def handle(self) -> None:
                    _handle_ws_conn(self.request)

            class _TlsWs(socketserver.BaseRequestHandler):
                def handle(self) -> None:
                    try:
                        s = tls_ctx.wrap_socket(self.request, server_side=True)
                    except ssl.SSLError:
                        return
                    try:
                        _handle_ws_conn(s)
                    finally:
                        s.close()

            class _Srv(socketserver.ThreadingTCPServer):
                allow_reuse_address = True
                daemon_threads = True

            with _Srv(("127.0.0.1", 0), _PlainWs) as ws_srv, _Srv(
                ("127.0.0.1", 0), _TlsWs
            ) as wss_srv:
                ws_port = ws_srv.server_address[1]
                wss_port = wss_srv.server_address[1]
                threading.Thread(target=ws_srv.serve_forever, daemon=True).start()
                threading.Thread(target=wss_srv.serve_forever, daemon=True).start()
                source = f'''\
import asyncio
import aiohttp


async def go() -> None:
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("ws://127.0.0.1:{ws_port}/echo", protocols=["chat"]) as ws:
            print("proto", ws.protocol)
            await ws.send_str("hi")
            print("str", await ws.receive_str())
            await ws.send_bytes(b"xy")
            print("bin", (await ws.receive_bytes()).decode("utf-8"))
            await ws.send_json({{"k": 1}})
            print("json", await ws.receive_str())
        bad_st = False
        try:
            async with s.ws_connect("ws://127.0.0.1:{ws_port}/bad-status") as ws:
                pass
        except aiohttp.WSServerHandshakeError as exc:
            bad_st = exc.status == 403
        print("bad_status", bad_st)
        bad_acc = False
        try:
            async with s.ws_connect("ws://127.0.0.1:{ws_port}/bad-accept") as ws:
                pass
        except aiohttp.WSServerHandshakeError:
            bad_acc = True
        print("bad_accept", bad_acc)
        async with s.ws_connect("ws://127.0.0.1:{ws_port}/bad-utf8") as ws:
            msg = await ws.receive()
            print("bad_utf8", msg.type == aiohttp.WSMsgType.ERROR)
        async with s.ws_connect("ws://127.0.0.1:{ws_port}/frag") as ws:
            got: list[str] = []
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    got.append(str(msg.data))
            print("frag", ",".join(got), ws.close_code)
        async with s.ws_connect("wss://localhost:{wss_port}/echo", heartbeat=0.2) as ws:
            await ws.send_str("secure")
            print("wss", await ws.receive_str())


def main(args: list[str]) -> None:
    asyncio.run(go())
'''
                _run_jvm_case(
                    self,
                    source,
                    [
                        "proto chat",
                        "str echo:hi",
                        "bin bin:xy",
                        'json echo:{"k": 1}',
                        "bad_status True",
                        "bad_accept True",
                        "bad_utf8 True",
                        "frag hello!,pong-ok 1000",
                        "wss echo:secure",
                    ],
                    jvm_args=cert.jvm_args,
                    timeout=30,
                )

    def test_https_20_and_100_concurrent_and_stress_cancel(self) -> None:
        with _temp_tls_cert() as cert:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(str(cert.cert_pem), str(cert.key_pem))
            for n in (20, 100):
                barrier = threading.Barrier(n, timeout=15.0)

                class _HttpsBarrier(BaseHTTPRequestHandler):
                    def do_GET(self, gate: threading.Barrier = barrier) -> None:
                        if self.path == "/barrier":
                            gate.wait()
                        body = b"ok"
                        self.send_response(200)
                        self.send_header("Content-Length", str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)

                    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                        pass

                class _TSrv(ThreadingHTTPServer):
                    daemon_threads = True
                    allow_reuse_address = True
                    request_queue_size = 200

                srv = _TSrv(("127.0.0.1", 0), _HttpsBarrier)
                srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
                port = srv.server_address[1]
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                try:
                    source = f'''\
import asyncio
import aiohttp


async def fetch(s: aiohttp.ClientSession, url: str) -> int:
    async with s.get(url) as r:
        data = await r.read()
        return len(data)


async def go() -> None:
    conn = aiohttp.TCPConnector(limit=0)
    to = aiohttp.ClientTimeout(total=300.0, sock_connect=300.0)
    async with aiohttp.ClientSession(connector=conn, timeout=to) as s:
        res = await asyncio.gather(
            *[fetch(s, "https://localhost:{port}/barrier") for _ in range({n})]
        )
    await conn.close()
    ok = 0
    for x in res:
        if x == 2:
            ok = ok + 1
    print("N={n}", ok)


def main(args: list[str]) -> None:
    asyncio.run(go())
'''
                    _run_jvm_case(
                        self,
                        source,
                        [f"N={n} {n}"],
                        jvm_args=cert.jvm_args,
                        timeout=40,
                    )
                finally:
                    srv.shutdown()
                    srv.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
