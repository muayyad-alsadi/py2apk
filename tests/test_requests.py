"""Run the packaged ``requests`` module on the JVM against a local server.

The same program runs under CPython when the host ``requests`` is
installed. Both outputs must match the fixed text in this file.
"""

from __future__ import annotations

import textwrap
import unittest

from _compile_helpers import _host_module_output, _serving
from test_python_idioms import _run_program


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
    return _host_module_output("requests", source)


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

    def test_cookies_auth_files_proxies_and_base64(self) -> None:
        with _serving() as server, _serving() as proxy:
            base = f"http://127.0.0.1:{server.port}"
            proxy_url = f"http://127.0.0.1:{proxy.port}"
            source = (
                "import base64\n"
                "import requests\n"
                "def main(args: list[str]) -> None:\n"
                '    enc = base64.b64encode(b"hello world!")\n'
                '    dec = base64.b64decode(enc)\n'
                '    print("b64", enc.decode("utf-8"), dec.decode("utf-8"))\n'
                '    dec2 = base64.b64decode("dTpw")\n'
                '    print("b64str", dec2.decode("utf-8"))\n'
                f'    base = "{base}"\n'
                "    with requests.Session() as s:\n"
                '        s.get(base + "/login")\n'
                '        r = s.get(base + "/cookies")\n'
                '        print("cookies", r.text)\n'
                '        r = s.get(base + "/cookies", cookies={"extra": "1"})\n'
                '        print("cookies-extra", r.text)\n'
                '    r = requests.get(base + "/echo", auth=("u", "p"))\n'
                '    print("auth", r.text)\n'
                '    r = requests.post(base + "/multipart", data={"k": "v"}, files={"up": ("a.txt", b"data123", "text/plain")})\n'
                '    print("files", r.text.startswith("True|"), "a.txt" in r.text, "data123" in r.text, "name=\\"k\\"" in r.text)\n'
                f'    r = requests.get(base + "/echo", proxies={{"http": "{proxy_url}"}})\n'
                '    print("proxy", r.text.startswith("PROXY|GET|"))\n'
            )
            jvm_out = _run_program(self, source)
            expected = (
                "b64 aGVsbG8gd29ybGQh hello world!\n"
                "b64str u:p\n"
                "cookies sid=abc; tok=xyz\n"
                "cookies-extra extra=1; sid=abc; tok=xyz\n"
                "auth GET|/echo|-|Basic dTpw|\n"
                "files True True True True\n"
                "proxy True\n"
            )
            self.assertEqual(jvm_out, expected)
            host = _host_output(source)
            if host is not None:
                self.assertEqual(host, expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
