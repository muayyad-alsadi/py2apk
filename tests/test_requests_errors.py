"""Error rows and Session methods of the packaged requests module.

Each program runs on the JVM. When the host requests is installed, the
same program also runs on CPython, and both outputs must match.
"""

from __future__ import annotations

import textwrap
import unittest
from pathlib import Path

from test_python_idioms import _run_program
from test_requests import _host_output, _serving

_REPO = Path(__file__).resolve().parent.parent


def _source(body: str) -> str:
    """Wrap ``body`` in ``main``. The body is plain Python."""
    return (
        "import requests\n"
        "def main(args: list[str]) -> None:\n"
        + textwrap.indent(textwrap.dedent(body), "    ")
    )


class RequestsErrorAndSessionTests(unittest.TestCase):
    def _both(self, body: str, expected: str) -> None:
        """Compare the JVM output, and the CPython output when it exists."""
        source = _source(body)
        self.assertEqual(_run_program(self, source), expected)
        host = _host_output(source)
        if host is not None:
            self.assertEqual(host, expected)

    def test_session_methods_send_their_verbs(self) -> None:
        with _serving() as server:
            base = f"http://127.0.0.1:{server.port}"
            self._both(
                f'''
                s = requests.Session()
                print(s.post("{base}/echo", data="a").text)
                print(s.put("{base}/echo", data="b").text)
                print(s.delete("{base}/echo").text)
                print(s.options("{base}/echo").text)
                r = s.head("{base}/echo")
                print("head", r.status_code, r.text == "")
                s.close()
                ''',
                "POST|/echo|-|-|a\n"
                "PUT|/echo|-|-|b\n"
                "DELETE|/echo|-|-|\n"
                "OPTIONS|/echo|-|-|\n"
                "head 200 True\n",
            )

    def test_invalid_url_is_caught_by_its_own_name(self) -> None:
        self._both(
            '''
            try:
                requests.get("http://")
            except requests.exceptions.InvalidURL:
                print("invalid-url", "InvalidURL")
            ''',
            "invalid-url InvalidURL\n",
        )

    def test_https_to_a_plain_server_is_ssl_error(self) -> None:
        with _serving() as server:
            self._both(
                f'''
                try:
                    requests.get("https://127.0.0.1:{server.port}/echo", timeout=5)
                except requests.exceptions.SSLError:
                    print("ssl", "SSLError")
                ''',
                "ssl SSLError\n",
            )

    def test_real_connect_timeout_is_connect_timeout(self) -> None:
        # 10.255.255.1 is a private address that does not answer.
        self._both(
            '''
            try:
                requests.get("http://10.255.255.1/", timeout=0.5)
            except requests.exceptions.ConnectTimeout:
                print("connect", "ConnectTimeout")
            ''',
            "connect ConnectTimeout\n",
        )

    def test_bad_gzip_body_is_request_exception(self) -> None:
        with _serving() as server:
            self._both(
                f'''
                try:
                    requests.get("http://127.0.0.1:{server.port}/badgzip")
                except requests.exceptions.RequestException:
                    print("bad-gzip", "RequestException")
                ''',
                "bad-gzip RequestException\n",
            )

    def test_module_request_and_url_rules(self) -> None:
        with _serving() as server:
            base = f"http://127.0.0.1:{server.port}"
            self._both(
                f'''
                r = requests.request("PUT", "{base}/echo", data="r")
                print(r.text)
                r = requests.get("{base}/a b", params={{"a": ["1", "2"]}})
                print(r.text)
                ''',
                "PUT|/echo|-|-|r\nGET|/a%20b?a=1&a=2|-|-|\n",
            )

    def test_each_error_row_is_a_request_exception(self) -> None:
        with _serving() as server:
            base = f"http://127.0.0.1:{server.port}"
            self._both(
                f'''
                rows = [
                    ("MissingSchema", "nohost", 0),
                    ("InvalidSchema", "ftp://x/", 0),
                    ("InvalidURL", "http://", 0),
                    ("ConnectTimeout", "http://10.255.255.1/", 1),
                    ("ReadTimeout", "{base}/slow", 2),
                    ("SSLError", "https://127.0.0.1:{server.port}/echo", 3),
                    ("ConnectionError", "http://127.0.0.1:1/", 4),
                    ("TooManyRedirects", "{base}/loop", 5),
                ]
                for name, url, number in rows:
                    try:
                        requests.get(url, timeout=0.5)
                    except requests.exceptions.RequestException:
                        print(name, "RequestException")
                ''',
                "MissingSchema RequestException\n"
                "InvalidSchema RequestException\n"
                "InvalidURL RequestException\n"
                "ConnectTimeout RequestException\n"
                "ReadTimeout RequestException\n"
                "SSLError RequestException\n"
                "ConnectionError RequestException\n"
                "TooManyRedirects RequestException\n",
            )

    def test_wheel_source_lists_the_requests_package(self) -> None:
        self.assertTrue((_REPO / "Py2APK/stdlib/requests/exceptions.py").is_file())
        text = (_REPO / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('"Py2APK.stdlib.requests"', text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
