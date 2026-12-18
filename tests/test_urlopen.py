"""Tests for urllib.request.urlopen stdlib lowering and JVM round-trip."""

from __future__ import annotations

import gzip as py_gzip
import http.server
import re
import socket
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from _compile_helpers import _alias_catalog, _compiled_with_stdlib
from test_print_call_and_bytes_text import _find_jvm_tools

from Py2APK.cli_compile import compile_project
from Py2APK.compiler_j import JasminCompilerError
from Py2APK.stdlib_cache import ensure_stdlib_jasmin


class _FixtureHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/plain":
            self._send_bytes(200, "hello plain café".encode(), {"X-Test": "ok"})
            return
        if self.path == "/gzip":
            payload = py_gzip.compress("hello gzip café".encode())
            self._send_bytes(200, payload, {"Content-Encoding": "gzip"})
            return
        if self.path == "/empty":
            self._send_bytes(200, b"", {})
            return
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/plain")
            self.end_headers()
            return
        if self.path == "/notfound":
            self._send_bytes(404, b"missing", {})
            return
        self._send_bytes(500, b"boom", {})

    def _send_bytes(self, code: int, body: bytes, extra: dict[str, str]) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        for key, value in extra.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        _ = self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


_EXPECTED_SAMPLE_JASMIN = (
    "invokestatic urllib/request/urlopen(Ljava/lang/String;I)Lurllib/request/HTTPResponse;",
    "invokestatic gzip/decompress([B)[B",
    "invokestatic java/util/Arrays/copyOfRange([BII)[B",
    "CodingErrorAction/REPLACE",
    "invokevirtual urllib/request/HTTPHeaders/get",
    "invokevirtual urllib/request/HTTPResponse/__enter__",
    "invokevirtual urllib/request/HTTPResponse/__exit__",
    "getfield urllib/request/HTTPResponse/status I",
    "getfield urllib/request/HTTPResponse/url Ljava/lang/String;",
)

_REJECTED_SNIPPETS: dict[str, str] = {
    "no_args": "import urllib.request\ndef f() -> None:\n    urllib.request.urlopen()\n",
    "extra_args": "import urllib.request\ndef f(u: str) -> None:\n    urllib.request.urlopen(u, 1000, 2000)\n",
    "bad_timeout_str": "import urllib.request\ndef f(u: str) -> None:\n    urllib.request.urlopen(u, u)\n",
    "bad_timeout_kwarg_str": "import urllib.request\ndef f(u: str) -> None:\n    urllib.request.urlopen(u, timeout='5')\n",
    "bad_timeout_kwarg_float": "import urllib.request\ndef f(u: str) -> None:\n    urllib.request.urlopen(u, timeout=1.5)\n",
    "bad_timeout_kwarg_bool": "import urllib.request\ndef f(u: str) -> None:\n    urllib.request.urlopen(u, timeout=True)\n",
    "unknown_kwarg": "import urllib.request\ndef f(u: str) -> None:\n    urllib.request.urlopen(u, data=b'x')\n",
    "int_arg": "import urllib.request\ndef f() -> None:\n    urllib.request.urlopen(1)\n",
    "bytes_arg": "import urllib.request\ndef f() -> None:\n    urllib.request.urlopen(b'x')\n",
    "request_attr": "import urllib.request\ndef f() -> None:\n    urllib.request.Request('http://x')\n",
    "request_from": "from urllib.request import Request\ndef f() -> None:\n    Request('http://x')\n",
    "headers_two_args": (
        "import urllib.request\n"
        "def f(u: str) -> None:\n"
        "    with urllib.request.urlopen(u) as r:\n"
        "        r.headers.get('X', 'd')\n"
    ),
    "unrelated_cast": (
        "from typing import cast\n"
        "from java.lang import StringBuilder\n"
        "def f(x: str) -> StringBuilder:\n"
        "    return cast(StringBuilder, x)\n"
    ),
}


def _compile_and_assemble(
    root: Path, source: str, jasmin_jar: Path, java_bin: str
) -> Path:
    src = root / "src"
    classes = root / "classes"
    src.mkdir()
    classes.mkdir()
    _ = (src / "Main.py").write_text(source, encoding="utf-8")
    _ = (root / "AndroidManifest.xml").write_text("<manifest />", encoding="utf-8")
    _alias_catalog(root / "jars.db")
    if compile_project(root) != 0:
        raise AssertionError("compile_project failed")
    out = root / ".py2apk" / "j"
    py2apk_j = ensure_stdlib_jasmin() / "py2apk.j"
    for j_path in [*sorted(out.rglob("*.j")), py2apk_j]:
        _ = subprocess.run(  # noqa: S603
            [java_bin, "-jar", str(jasmin_jar), "-d", str(classes), str(j_path)],
            check=True,
            capture_output=True,
            text=True,
        )
    return classes


def _unused_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _sample_source(header: str, call: str) -> str:
    return "\n".join(
        (
            header,
            "",
            "def show(url: str) -> None:",
            f"    with {call}(url) as response:",
            "        data = response.read()",
            '        if response.headers.get("Content-Encoding") == "gzip":',
            "            import gzip",
            "            data = gzip.decompress(data)",
            "        print(response.status)",
            "        print(response.getcode())",
            "        print(response.url)",
            "        print(response.geturl())",
            '        print(response.headers.get("Content-Type"))',
            '        print(data[:300].decode("utf-8", errors="replace"))',
            "",
        )
    )


class UrlopenCompileTests(unittest.TestCase):
    def test_compile_import_forms_and_sample(self) -> None:
        forms = {
            "dotted": ("import urllib.request", "urllib.request.urlopen"),
            "short": ("import urllib.request", "request.urlopen"),
            "from": ("from urllib.request import urlopen", "urlopen"),
        }
        for label, (header, call) in forms.items():
            with self.subTest(case=label):
                jasmin = _compiled_with_stdlib(_sample_source(header, call))
                for needle in _EXPECTED_SAMPLE_JASMIN:
                    self.assertIn(needle, jasmin)

    def test_cached_request_and_parse_jasmin(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / "stdlib_j"
            _ = ensure_stdlib_jasmin(cache=cache)
            request_j = (cache / "urllib" / "request.j").read_text(encoding="utf-8")
            response_j = (cache / "urllib" / "HTTPResponse.j").read_text(encoding="utf-8")
            headers_j = (cache / "urllib" / "HTTPHeaders.j").read_text(encoding="utf-8")
            parse_j = (cache / "urllib" / "parse.j").read_text(encoding="utf-8")

            self.assertIn(".class public urllib/request", request_j)
            self.assertIn("checkcast java/net/HttpURLConnection", request_j)
            self.assertIn("setRequestProperty", request_j)
            self.assertIn("getResponseCode()I", request_j)
            self.assertIn("disconnect()V", request_j)

            self.assertIn(".class public urllib/request/HTTPResponse", response_j)
            self.assertIn("java/io/BufferedInputStream", response_j)
            self.assertIn("getInputStream()Ljava/io/InputStream;", response_j)
            self.assertIn("getURL()Ljava/net/URL;", response_j)
            self.assertIn("toByteArray()[B", response_j)
            self.assertIn("disconnect()V", response_j)

            self.assertIn(".class public urllib/request/HTTPHeaders", headers_j)
            self.assertIn("getHeaderField(Ljava/lang/String;)Ljava/lang/String;", headers_j)

            self.assertIn(".class public urllib/parse", parse_j)

    def test_dotted_and_short_module_class_annotations(self) -> None:
        cases = {
            "dotted_annotation": (
                "import urllib.request\n\n"
                "def fetch(url: str) -> urllib.request.HTTPResponse:\n"
                "    return urllib.request.urlopen(url)\n"
            ),
            "short_annotation": (
                "import urllib.request\n\n"
                "def fetch(url: str) -> request.HTTPResponse:\n"
                "    return request.urlopen(url)\n"
            ),
        }
        for label, source in cases.items():
            with self.subTest(case=label):
                jasmin = _compiled_with_stdlib(source)
                self.assertIn(
                    ".method public static fetch(Ljava/lang/String;)"
                    "Lurllib/request/HTTPResponse;",
                    jasmin,
                )

    def test_rejections(self) -> None:
        for label, snippet in _REJECTED_SNIPPETS.items():
            with self.subTest(case=label), self.assertRaises(JasminCompilerError):
                _ = _compiled_with_stdlib(snippet)


_TIMEOUT_CALL_CASES: dict[str, tuple[str, str]] = {
    "omitted": ("urllib.request.urlopen(url)", "iconst_0"),
    "positional": ("urllib.request.urlopen(url, 2500)", "sipush 2500"),
    "keyword": ("urllib.request.urlopen(url, timeout=1500)", "sipush 1500"),
}


class UrlopenTimeoutTests(unittest.TestCase):
    def test_timeout_call_forms_and_setter_order(self) -> None:
        descriptor = (
            "invokestatic urllib/request/urlopen(Ljava/lang/String;I)"
            "Lurllib/request/HTTPResponse;"
        )
        for label, (call_expr, expected_const) in _TIMEOUT_CALL_CASES.items():
            source = (
                "import urllib.request\n\n"
                "def fetch(url: str) -> urllib.request.HTTPResponse:\n"
                f"    return {call_expr}\n"
            )
            with self.subTest(case=label):
                jasmin = _compiled_with_stdlib(source)
                self.assertIn(expected_const, jasmin)
                self.assertIn(descriptor, jasmin)
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / "stdlib_j"
            _ = ensure_stdlib_jasmin(cache=cache)
            request_j = (cache / "urllib" / "request.j").read_text(encoding="utf-8")
            response_idx = request_j.index("getResponseCode()I")
            self.assertLess(request_j.index("setConnectTimeout(I)V"), response_idx)
            self.assertLess(request_j.index("setReadTimeout(I)V"), response_idx)
        start = request_j.index(".method public static urlopen")
        body = request_j[start : request_j.index(".end method", start)]
        # timeout is local 1 of the static urlopen(String, int).
        for setter in ("setConnectTimeout(I)V", "setReadTimeout(I)V"):
            with self.subTest(setter=setter):
                self.assertRegex(
                    body, rf"iload 1\n    invokevirtual \S+/{re.escape(setter)}"
                )
        self._assert_setup_failure_disconnects(body)

    def _assert_setup_failure_disconnects(self, body: str) -> None:
        catch = re.search(
            r"\.catch java/lang/Throwable from (\S+) to (\S+) using (\S+)", body
        )
        self.assertIsNotNone(catch)
        if catch is None:
            return
        start, end, handler = (body.index(f"{label}:") for label in catch.groups())
        self.assertLess(start, body.index("setConnectTimeout(I)V"))
        self.assertLess(body.index("getResponseCode()I"), end)
        handler_body = body[handler : body.index("athrow", handler)]
        self.assertIn("disconnect()V", handler_body)


def _run_main_source(
    test: unittest.TestCase, source: str, *args: str
) -> subprocess.CompletedProcess[str]:
    tools = _find_jvm_tools()
    if tools is None:
        test.skipTest("jasmin or JDK not available")
    jasmin_jar, _javac_bin, java_bin = tools
    with tempfile.TemporaryDirectory() as temporary:
        classes = _compile_and_assemble(Path(temporary), source, jasmin_jar, java_bin)
        return subprocess.run(  # noqa: S603
            [java_bin, "-Xverify:all", "-cp", str(classes), "Main", *args],
            check=False,
            capture_output=True,
            text=True,
        )


class UrlopenNegativeTimeoutTests(unittest.TestCase):
    def test_jvm_negative_timeout_raises(self) -> None:
        source = "\n".join(
            (
                "import urllib.request",
                "",
                "def main(args: list[str]) -> None:",
                "    with urllib.request.urlopen(args[0], -1) as response:",
                "        print(response.status)",
                "",
            )
        )
        url = f"http://127.0.0.1:{_unused_loopback_port()}/plain"
        res = _run_main_source(self, source, url)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("IllegalArgumentException", res.stderr)


class UrlopenJvmRoundTripTests(unittest.TestCase):
    def test_jvm_urllib_parse_quote_regression(self) -> None:
        source = (
            "import urllib.parse\n"
            "\n"
            "def main(args: list[str]) -> None:\n"
            '    print(urllib.parse.quote("a b"))\n'
        )
        res = _run_main_source(self, source)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.strip(), "a%20b")

    def test_jvm_round_trip_http_cases(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, _javac_bin, java_bin = tools

        server = http.server.HTTPServer(("127.0.0.1", 0), _FixtureHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)

        driver = "\n".join(
            (
                "import urllib.request",
                "",
                "def main(args: list[str]) -> None:",
                "    with urllib.request.urlopen(args[0]) as response:",
                "        data = response.read()",
                '        if response.headers.get("Content-Encoding") == "gzip":',
                "            import gzip",
                "            data = gzip.decompress(data)",
                "        print(response.status)",
                "        print(response.getcode())",
                "        print(response.geturl())",
                '        missing = response.headers.get("X-Missing")',
                "        if missing is None:",
                '            print("NONE")',
                "        else:",
                "            print(missing)",
                '        print(data[:300].decode("utf-8", errors="replace"))',
                "",
            )
        )
        base = f"http://127.0.0.1:{port}"
        with tempfile.TemporaryDirectory() as temporary:
            classes = _compile_and_assemble(
                Path(temporary), driver, jasmin_jar, java_bin
            )
            self._assert_ok_cases(java_bin, classes, base)
            self._assert_error_cases(java_bin, classes, base)

    def _assert_ok_cases(self, java_bin: str, classes: Path, base: str) -> None:
        cases = (
            ("plain", f"{base}/plain", ["200", "200", f"{base}/plain", "NONE", "hello plain café"]),
            ("gzip", f"{base}/gzip", ["200", "200", f"{base}/gzip", "NONE", "hello gzip café"]),
            ("empty", f"{base}/empty", ["200", "200", f"{base}/empty", "NONE", ""]),
            ("redirect", f"{base}/redirect", ["200", "200", f"{base}/plain", "NONE", "hello plain café"]),
        )
        for label, url, expected in cases:
            with self.subTest(case=label):
                res = subprocess.run(  # noqa: S603
                    [java_bin, "-Xverify:all", "-cp", str(classes), "Main", url],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.stdout.splitlines(), expected)

    def _assert_error_cases(self, java_bin: str, classes: Path, base: str) -> None:
        refused_port = _unused_loopback_port()
        cases = (
            ("404", f"{base}/notfound", "HTTP Error 404"),
            ("500", f"{base}/error", "HTTP Error 500"),
            ("file_scheme", "file:///etc/hosts", "unknown url type:"),
            ("refused", f"http://127.0.0.1:{refused_port}/plain", "ConnectException"),
        )
        for label, url, expected_err in cases:
            with self.subTest(case=label):
                res = subprocess.run(  # noqa: S603
                    [java_bin, "-Xverify:all", "-cp", str(classes), "Main", url],
                    check=False,
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(res.returncode, 0)
                self.assertIn(expected_err, res.stderr)
