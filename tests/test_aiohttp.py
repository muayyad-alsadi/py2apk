"""Tests for the packaged ``aiohttp`` client on the JVM and host CPython."""

from __future__ import annotations

import ast
import subprocess
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from _compile_helpers import (
    _compiled_with_stdlib_outputs,
    _host_module_output,
    _serving,
)
from test_python_idioms import _run_program

from Py2APK.compiler_j import JasminCompilerError


def _host_aiohttp_output(source: str) -> str | None:
    return _host_module_output("aiohttp", source, fail_on_error=True)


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
