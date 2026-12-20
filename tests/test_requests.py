"""Run the packaged ``requests`` module on the JVM against a local server.

The same program runs under CPython when the host ``requests`` is
installed. Both outputs must match the fixed text in this file.
"""

from __future__ import annotations

import gzip
import subprocess
import sys
import textwrap
import time
import unittest
from collections.abc import Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from typing import cast

from test_python_idioms import _run_program

_SERVER_LOCK = Lock()


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.seen: list[tuple[str, str, str, str, str]] = []

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    def record(self, method: str, path: str, auth: str, ctype: str, body: str) -> None:
        with _SERVER_LOCK:
            self.seen.append((method, path, auth, ctype, body))

    def hits(self, path: str) -> int:
        with _SERVER_LOCK:
            return sum(1 for entry in self.seen if entry[1] == path)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0") or "0")
        return self.rfile.read(length) if length > 0 else b""

    def _send(self, code: int, body: bytes, headers: list[tuple[str, str]]) -> None:
        self.send_response(code)
        for name, value in headers:
            self.send_header(name, value)
        if code not in (204, 304):
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command == "HEAD" or code in (204, 304):
            return
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            return

    def _handle(self) -> None:
        server = cast(_Server, self.server)
        raw = self._body()
        body_text = raw.decode("utf-8", "replace")
        ctype = self.headers.get("Content-Type", "-")
        auth = self.headers.get("Authorization", "-")
        server.record(self.command, self.path, auth, ctype, body_text)
        path = self.path.split("?", 1)[0]
        parts = path.split("/")
        if path == "/close" and self.command == "POST":
            self.close_connection = True
            return
        if path == "/slow":
            time.sleep(2)
            self._send(200, b"late", [])
            return
        if path == "/gzip":
            packed = gzip.compress(b"packed text")
            self._send(
                200, packed, [("Content-Type", "text/plain"), ("Content-Encoding", "gzip")]
            )
            return
        if path == "/head-gzip":
            self._send(
                200, b"", [("Content-Type", "text/plain"), ("Content-Encoding", "gzip")]
            )
            return
        if path == "/empty204":
            self._send(204, b"", [])
            return
        if path == "/latin1":
            self._send(
                200,
                b"caf\xe9",
                [("Content-Type", "text/plain; charset=iso-8859-1")],
            )
            return
        if path == "/dup":
            self._send(
                200,
                b"ok",
                [("Content-Type", "text/plain"), ("X-Dup", "a"), ("X-Dup", "b")],
            )
            return
        if path == "/json":
            self._send(
                200,
                b'{"a": 1, "b": [2, 3]}',
                [("Content-Type", "application/json")],
            )
            return
        if len(parts) == 3 and parts[1] == "status":
            code = int(parts[2])
            self._send(code, f"error {code}".encode(), [("Content-Type", "text/plain")])
            return
        if path == "/loop":
            self._send(302, b"", [("Location", "/loop")])
            return
        if path == "/gofile":
            self._send(302, b"", [("Location", "file:///etc/hostname")])
            return
        if len(parts) == 4 and parts[1] == "go":
            # /go/<code>/echo: relative Location to /echo
            self._send(int(parts[2]), b"", [("Location", "/" + parts[3])])
            return
        if len(parts) == 4 and parts[1] == "goabs":
            # /goabs/<code>/<port>: absolute Location to another port
            location = f"http://127.0.0.1:{parts[3]}/echo"
            self._send(int(parts[2]), b"", [("Location", location)])
            return
        sent_type = ctype if ctype == "application/json" else "-"
        if path == "/badgzip":
            self._send(
                200,
                b"not gzip data",
                [("Content-Type", "text/plain"), ("Content-Encoding", "gzip")],
            )
            return
        line = f"{self.command}|{self.path}|{sent_type}|{auth}|{body_text}"
        self._send(200, line.encode("utf-8"), [("Content-Type", "text/plain; charset=utf-8")])

    do_GET = _handle
    do_POST = _handle
    do_PUT = _handle
    do_PATCH = _handle
    do_DELETE = _handle
    do_HEAD = _handle
    do_OPTIONS = _handle


@contextmanager
def _serving() -> Generator[_Server]:
    server = _Server()
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def _program(port: int) -> str:
    """One program with a labelled line per check. Valid Python and Py2APK."""
    base = f"http://127.0.0.1:{port}"
    body = f'''
import requests

def main(args: list[str]) -> None:
    base = "{base}"
    r = requests.get(base + "/echo", params={{"a": "1", "c": None}}, headers={{"X-One": "v"}})
    print("get", r.status_code, r.text)
    r = requests.post(base + "/echo", data="abc")
    print("post-str", r.text)
    r = requests.put(base + "/echo", data="abc")
    print("put", r.text)
    r = requests.delete(base + "/echo")
    print("delete", r.text)
    r = requests.options(base + "/echo")
    print("options", r.text)
    r = requests.post(base + "/echo", json={{"a": 1}})
    print("json", r.text)
    r = requests.post(base + "/echo", data={{"k": "v"}})
    print("form", r.text)
    s = requests.Session()
    s.headers.update({{"Authorization": "Bearer s"}})
    r = requests.get(base + "/echo", headers={{"Authorization": "Bearer c"}})
    print("session-call-wins", r.text)
    r = s.get(base + "/echo")
    print("session", r.text)
    r = requests.get(base + "/go/302/echo")
    print("302-get", r.text, r.url, len(r.history))
    r = requests.post(base + "/go/302/echo", data="b")
    print("302-post", r.text)
    r = requests.put(base + "/go/302/echo", data="b")
    print("302-put", r.text)
    r = requests.post(base + "/go/307/echo", data="keep")
    print("307-post", r.text)
    r = requests.get(base + "/go/308/echo")
    print("308-get", r.text)
    r = requests.head(base + "/go/302/echo")
    print("head-default", r.status_code, r.text == "")
    r = requests.get(base + "/go/302/echo", allow_redirects=False)
    print("no-follow", r.status_code, r.headers["Location"])
    r = requests.get(base + "/gzip")
    print("gzip", r.text)
    r = requests.head(base + "/head-gzip")
    print("head-gzip", r.status_code, r.text == "")
    r = requests.get(base + "/empty204")
    print("204", r.status_code, r.text == "", r.ok)
    r = requests.get(base + "/latin1")
    print("latin1", r.encoding, r.text == "caf" + chr(233))
    r = requests.get(base + "/dup")
    print("dup", r.headers["X-Dup"])
    r = requests.get(base + "/json")
    print("json-body", r.json()["a"], r.json()["b"][1])
    r = requests.get(base + "/status/404")
    print("404", r.status_code, r.ok, r.text)
    try:
        r.raise_for_status()
    except requests.exceptions.HTTPError as err:
        print("404-raise", err.response.status_code)
    with requests.get(base + "/status/500") as r:
        print("500-with", r.status_code)
    r.close()
    r.close()
    try:
        requests.get("nohost")
    except requests.exceptions.MissingSchema:
        print("missing", "yes")
    try:
        requests.get("ftp://x/")
    except requests.exceptions.InvalidSchema:
        print("invalid-schema", "yes")
    try:
        requests.get("http://")
    except requests.RequestException:
        print("invalid-url", "yes")
    try:
        requests.get(base + "/loop")
    except requests.TooManyRedirects:
        print("loop", "yes")
    try:
        requests.post(base + "/close", data="x")
    except requests.ConnectionError:
        print("close-post", "yes")
    try:
        requests.get(base + "/gofile")
    except requests.RequestException:
        print("file-redirect", "yes")
    try:
        requests.get(base + "/echo", timeout=0)
    except ValueError:
        print("timeout-zero", "yes")
    r = requests.get(base + "/echo", timeout=5)
    print("timeout-ok", r.status_code)
'''
    return textwrap.dedent(body).lstrip("\n")


_EXPECTED_LINES = [
    "get 200 GET|/echo?a=1|-|-|",
    "post-str POST|/echo|-|-|abc",
    "put PUT|/echo|-|-|abc",
    "delete DELETE|/echo|-|-|",
    "options OPTIONS|/echo|-|-|",
    'json POST|/echo|application/json|-|{"a": 1}',
    "form POST|/echo|-|-|k=v",
    "session-call-wins GET|/echo|-|Bearer c|",
    "session GET|/echo|-|Bearer s|",
    "302-get GET|/echo|-|-| http://127.0.0.1:{port}/echo 1",
    "302-post GET|/echo|-|-|",
    "302-put GET|/echo|-|-|",
    "307-post POST|/echo|-|-|keep",
    "308-get GET|/echo|-|-|",
    "head-default 302 True",
    "no-follow 302 /echo",
    "gzip packed text",
    "head-gzip 200 True",
    "204 204 True True",
    "latin1 iso-8859-1 True",
    "dup a, b",
    "json-body 1 3",
    "404 404 False error 404",
    "404-raise 404",
    "500-with 500",
    "missing yes",
    "invalid-schema yes",
    "invalid-url yes",
    "loop yes",
    "close-post yes",
    "file-redirect yes",
    "timeout-zero yes",
    "timeout-ok 200",
]


def _expected(port: int) -> str:
    lines = [line.replace("{port}", str(port)) for line in _EXPECTED_LINES]
    return "\n".join(lines) + "\n"


def _host_output(source: str) -> str | None:
    """Run the program with CPython and the host requests, or None if absent."""
    probe = subprocess.run(
        [sys.executable, "-c", "import requests"],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode != 0:
        return None
    run = subprocess.run(  # noqa: S603
        [sys.executable, "-c", source + "\nmain([])\n"],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    return run.stdout


class RequestsModuleTests(unittest.TestCase):
    def test_module_on_the_jvm_matches_expected_text(self) -> None:
        with _serving() as server:
            output = _run_program(self, _program(server.port))
        self.assertEqual(output, _expected(server.port))

    def test_host_requests_gives_the_same_text(self) -> None:
        with _serving() as server:
            host = _host_output(_program(server.port))
        if host is None:
            self.skipTest("host requests is not installed")
        self.assertEqual(host, _expected(server.port))

    def test_patch_raises_request_exception_on_the_jvm(self) -> None:
        with _serving() as server:
            source = (
                "import requests\n"
                "def main(args: list[str]) -> None:\n"
                "    try:\n"
                f'        requests.patch("http://127.0.0.1:{server.port}/echo")\n'
                "    except requests.RequestException:\n"
                '        print("patch", "raised")\n'
            )
            output = _run_program(self, source)
        self.assertEqual(output, "patch raised\n")

    def test_error_table_names_and_their_parents(self) -> None:
        source = (
            "import requests\n"
            "from requests.exceptions import SSLError, JSONDecodeError\n"
            "def main(args: list[str]) -> None:\n"
            "    try:\n"
            '        requests.get("http://127.0.0.1:1/")\n'
            "    except requests.exceptions.ConnectionError as err:\n"
            '        print("refused", "ConnectionError")\n'
            "    try:\n"
            '        requests.get("http://nonexistent.invalid/")\n'
            "    except requests.RequestException:\n"
            '        print("unknown-host", "RequestException")\n'
            "    try:\n"
            '        raise requests.ConnectTimeout("x")\n'
            "    except requests.Timeout:\n"
            '        print("connect-timeout", "Timeout")\n'
            "    try:\n"
            '        raise JSONDecodeError("x", "", 0)\n'
            "    except ValueError:\n"
            '        print("json-error", "ValueError")\n'
        )
        output = _run_program(self, source)
        self.assertEqual(
            output,
            "refused ConnectionError\n"
            "unknown-host RequestException\n"
            "connect-timeout Timeout\n"
            "json-error ValueError\n",
        )

    def test_read_timeout_is_a_read_timeout(self) -> None:
        with _serving() as server:
            source = (
                "import requests\n"
                "def main(args: list[str]) -> None:\n"
                "    try:\n"
                f'        requests.get("http://127.0.0.1:{server.port}/slow", timeout=0.5)\n'
                "    except requests.ReadTimeout:\n"
                '        print("read", "timeout")\n'
            )
            output = _run_program(self, source)
        self.assertEqual(output, "read timeout\n")

    def test_redirect_loop_keeps_history_and_stops_at_thirty(self) -> None:
        with _serving() as server:
            source = (
                "import requests\n"
                "def main(args: list[str]) -> None:\n"
                "    try:\n"
                f'        requests.get("http://127.0.0.1:{server.port}/loop")\n'
                "    except requests.TooManyRedirects:\n"
                '        print("stopped")\n'
            )
            output = _run_program(self, source)
            hops = server.hits("/loop")
        self.assertEqual(output, "stopped\n")
        self.assertEqual(hops, 31)

    def test_body_types_and_the_rule_that_data_wins(self) -> None:
        with _serving() as server:
            base = f"http://127.0.0.1:{server.port}"
            source = (
                "import requests\n"
                "def main(args: list[str]) -> None:\n"
                f'    base = "{base}"\n'
                '    r = requests.post(base + "/echo", data=b"raw")\n'
                '    print(r.text)\n'
                '    r = requests.post(base + "/echo", data="", json={"a": 1})\n'
                '    print(r.text)\n'
                '    r = requests.post(base + "/echo", data="x", json={"a": 1})\n'
                '    print(r.text)\n'
                '    try:\n'
                '        requests.post(base + "/echo", data=3.5)\n'
                '    except requests.RequestException:\n'
                '        print("bad-body", "RequestException")\n'
            )
            output = _run_program(self, source)
        self.assertEqual(
            output,
            "POST|/echo|-|-|raw\n"
            'POST|/echo|application/json|-|{"a": 1}\n'
            "POST|/echo|-|-|x\n"
            "bad-body RequestException\n",
        )

    def test_redirect_codes_301_303_change_method_as_cpython(self) -> None:
        with _serving() as server:
            base = f"http://127.0.0.1:{server.port}"
            source = (
                "import requests\n"
                "def main(args: list[str]) -> None:\n"
                f'    base = "{base}"\n'
                '    r = requests.post(base + "/go/301/echo", data="p")\n'
                '    print("301-post", r.text)\n'
                '    r = requests.put(base + "/go/301/echo", data="q")\n'
                '    print("301-put", r.text)\n'
                '    r = requests.put(base + "/go/303/echo", data="r")\n'
                '    print("303-put", r.text)\n'
                '    r = requests.head(base + "/go/303/echo", allow_redirects=True)\n'
                '    print("303-head", r.status_code, r.text == "")\n'
                '    r = requests.delete(base + "/go/302/echo")\n'
                '    print("302-delete", r.text)\n'
            )
            output = _run_program(self, source)
        self.assertEqual(
            output,
            "301-post GET|/echo|-|-|\n"
            "301-put PUT|/echo|-|-|\n"
            "303-put GET|/echo|-|-|\n"
            "303-head 200 True\n"
            "302-delete GET|/echo|-|-|\n",
        )

    def test_authorization_is_dropped_for_another_port_only(self) -> None:
        with _serving() as first, _serving() as second:
            source = (
                "import requests\n"
                "def main(args: list[str]) -> None:\n"
                f'    h = {{"Authorization": "Bearer t"}}\n'
                f'    r = requests.get("http://127.0.0.1:{first.port}/goabs/302/{second.port}", headers=h)\n'
                "    print(r.text)\n"
                f'    r = requests.get("http://127.0.0.1:{first.port}/goabs/302/{first.port}", headers=h)\n'
                "    print(r.text)\n"
            )
            output = _run_program(self, source)
            other = second.seen
        self.assertEqual(
            output,
            "GET|/echo|-|-|\nGET|/echo|-|Bearer t|\n",
        )
        self.assertEqual(other[-1][2], "-")


if __name__ == "__main__":
    unittest.main(verbosity=2)
