# Facts: Implement simple requests HTTP client over HttpURLConnection

## Current State (Verified)

- `Py2APK/stdlib/` has no `requests.py`. `import requests` falls through
  to host CPython's `requests` (if installed) or fails to resolve, and
  host `requests` does not compile in the Py2APK subset.
- `Py2APK/stdlib/urllib/request.py` already implements a blocking GET
  `urlopen(url: str, timeout: int = 0) -> HTTPResponse` on
  `java.net.HttpURLConnection`.
- `Py2APK/stdlib/urllib/parse.py` already provides `urlsplit`, `urlparse`,
  `quote`, `quote_plus`, `unquote`, `unquote_plus`, and
  `urlencode(query: Map) -> str`.
- `Py2APK/stdlib/json.py` already provides `loads(s: str) -> Object`,
  `dumps(obj: Object, indent: int | None = None) -> str`, and
  `JSONDecodeError`. Dynamic `Object` subscripting (such as
  `resp.json()["args"]`) is supported by `compiler_j` (see
  `tests/idioms/json_dynamic.py` and `docs/covered.md`).
- `ty-stubs/java/net.pyi` currently stubs only `getHeaderField`,
  `getInputStream`, `setConnectTimeout`, `setReadTimeout`,
  `setRequestProperty`, and `getURL` on `URLConnection`, and only
  `getResponseCode` and `disconnect` on `HttpURLConnection`.
- `Py2APK/stdlib_cache.py` builds the minimal runtime catalog used to
  compile `Py2APK/stdlib/*.py` to `~/.cache/py2apk/stdlib_j/`.
- `ROADMAP.md` (`## java.net`) directs network code to prefer `java.net`
  (`URL`, `HttpURLConnection`) rather than adding OkHttp by default.

## Architectural Invariants & Constraints

- Keep all Java APIs Android API 1+ compatible (`URLConnection`,
  `HttpURLConnection`, `BufferedInputStream`, `ByteArrayOutputStream`,
  `OutputStream`, `IOException`, `SocketTimeoutException`).
- Match CPython `requests` parameter and attribute names and signatures;
  do not invent non-Python names on public surfaces.
- Unlike `urllib.request.urlopen`, `requests` accepts `timeout` in
  seconds (`int | float | None`) and converts to milliseconds for
  `setConnectTimeout` / `setReadTimeout`.
- Unlike `urllib.request.urlopen`, HTTP 4xx/5xx responses MUST return a
  populated `Response` (reading `getErrorStream()` when available) and
  only raise `HTTPError` when `resp.raise_for_status()` is called.
- Always disconnect `HttpURLConnection` after reading the response body
  (or on error) so connections do not leak.
- After editing any file under `Py2APK/stdlib/`, run
  `touch Py2APK/stdlib` so `stdlib_cache` rebuilds `stdlib_j/`.
- `just check` (`ty`) and `just lint` (`ruff`) MUST stay green.

## Non-Goals (Document in `docs/not-covered.md`)

- `Session`, cookie jars, `auth=`, `proxies=`, `verify=False`,
  `files=` multipart uploads, `stream=True` / `iter_content`,
  `PreparedRequest`, `hooks`, and HTTP/2.

## File & Interface Contracts

- Relevant files:
  - `Py2APK/stdlib/requests.py`
  - `Py2APK/stdlib_cache.py`
  - `ty-stubs/java/net.pyi`
  - `tests/test_requests.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`

## Git Pin Points
- goal created: `77101cb`
