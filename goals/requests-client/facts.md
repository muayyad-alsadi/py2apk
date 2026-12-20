# Facts: Implement simple requests HTTP client over HttpURLConnection

Each fact in "Measured" comes from a probe on 2026-12-20: OpenJDK
25.0.5.1, `requests` 2.34.2, and the Android 34 platform source in the
SDK. No probe ran on an Android device.

## Measured: the platform

- **Redirects differ.** This is what each one does by itself:

  | Case | OpenJDK | Android 34 source | CPython `requests` |
  |---|---|---|---|
  | `POST` + 302 | `GET` | `GET` | `GET` |
  | `PUT` + 302 | `PUT` again, body kept | `GET` | `GET` |
  | `POST` + 307 | `POST` again, body kept | returns 307 | `POST` again |
  | `GET` + 308 | returns 308 | follows | follows |
  | `http` to `https` | not followed | not followed | followed |

  Android source: `HttpEngine.followUpRequest`, and `HttpHandler`,
  which calls `setFollowSslRedirects(false)`.
- **OpenJDK sends a `POST` two times** when the server closes the
  connection with no answer. One call gave two requests on the server.
  With `setFixedLengthStreamingMode(int)` it sent one. The cost: on
  OpenJDK, a 401 to a request with a body then has no readable body
  (`getErrorStream()` is null). The status is still 401.
- **`PATCH`:** OpenJDK `setRequestMethod` throws `ProtocolException`.
  Android accepts it: `HttpURLConnectionImpl.METHODS` has `PATCH`.
- **`GET` with a body becomes `POST`** on both platforms, with no error.
- **Headers:** OpenJDK drops some request headers with no error. `Origin`
  was dropped. `Connection: close` was kept. A header value with a line
  break throws `IllegalArgumentException`.
- **Content type:** for a body with no `Content-Type`, both platforms add
  `application/x-www-form-urlencoded`. CPython adds nothing for a `str`
  or `bytes` body.
- **URL text:** OpenJDK sends a space in the URL as it is, and the server
  answers 400. Packaged
  `quote(url, safe="!#$%&'()*+,/:;=?@[]~")` is the fix. It keeps `%`.
- **`HEAD` with `Content-Encoding: gzip`** has an empty body, so there is
  nothing to unpack.
- **Keep-alive:** the platform keeps an idle connection when the body is
  read to its end, also when `disconnect()` comes after that.
- **Error types:** refused port is `ConnectException`, unknown host is
  `UnknownHostException`, slow server is `SocketTimeoutException`, and
  TLS failure is `SSLException`. All are `IOException`. A URL with no
  host gives a plain `IOException`, so check the host first.

## Measured: the compiler

- `int | float | None` does not compile (`unsupported annotation
  BinOp`). `timeout: float | None` does, and takes `3` and `0.5`.
- `isinstance(data, bytes)` does not compile (`unknown type 'bytes'`).
  `py2apk.is_array(data)` and then `cast(bytes, data)` works.
- `data: object`, `params: Map | None`, keyword calls, `@property`,
  `__repr__`, `__contains__`, `session.headers.update({...})`, and a
  class with the name `ConnectionError` all compile and run.
- `Py2APK/stdlib/requests.py` together with
  `Py2APK/stdlib/requests/exceptions.py` works. `requests.Timeout`,
  `from requests import Timeout`, and
  `from requests.exceptions import Timeout` all catch the same class.
- `except requests.exceptions.Timeout` with only `import requests`
  compiles, and then the program stops at start with
  `NoClassDefFoundError: requests$exceptions$Timeout`. The cause is the
  last line of `_resolve_type_name_raw` in `Py2APK/compiler_j/base.py`:
  it guesses a nested class. Any wrong name in `except` has this
  problem, for example `asyncio.TimeoutError`.
- A class has one base. A bare `dict` annotation in `Py2APK/stdlib`
  fails `ty` (`missing-type-argument`).
- `ty` finds `requests` only when the host has it. With no host package,
  `just check` fails with `import-not-found`.

## Measured: CPython `requests`

- `Session()` takes no argument. `head` sets `allow_redirects=False`.
- `params={"a": [1, 2], "b": None}` on `http://h/a b?x=1#f` gives
  `http://h/a%20b?x=1&a=1&a=2#f`.
- `data={}` with `json={"a": 1}` sends the JSON. `json={}` sends `{}`.
- `"nohost"` raises `MissingSchema`, `"ftp://x/"` raises
  `InvalidSchema`, and `"http://"` raises `InvalidURL`. These three are
  siblings. `timeout=0` raises `ValueError`.

## Current State

- `import requests` fails now: `unsupported import 'requests'`. The
  search order is `src/`, `Py2APK/stdlib/`, then the host standard
  library. It does not include `site-packages`.
- `Py2APK/stdlib/urllib/request.py` has `urlopen`, a blocking `GET` with
  `timeout` in milliseconds. Status 400 and up is an `IOException`. It
  is not a base for `requests`.
- `Py2APK/stdlib/urllib/parse.py` has `urlsplit`, `quote`, and
  `urlencode(query: Map)`. `urlencode` writes `None` as text, and does
  not repeat a key for a list.
- `Py2APK/stdlib/json.py` has `loads`, `dumps`, and `JSONDecodeError`.
  The `json` parameter hides the module name, so import `loads` and
  `dumps` with an alias.
- `Py2APK/stdlib/gzip.py` has `decompress(data: bytes) -> bytes`.
- `pyproject.toml` lists each stdlib package by name. A new directory
  under `Py2APK/stdlib/` is not in the wheel until it is in that list.
- Templates use `minSdkVersion` 21 or higher.
- `ROADMAP.md`, part `java.net`, says to use `java.net` and not OkHttp.
- `tests/test_urlopen.py` has the test pattern for a packaged module.

## Why `HttpURLConnection`, and not our own HTTP on sockets

`templates/weather_builtin/src/__PACKAGE__/http_client.py` shows that
HTTP/1.1 in Python on a socket compiles and works. This is a real
alternative, so here is the comparison:

| | `HttpURLConnection` | Own HTTP on sockets |
|---|---|---|
| `PATCH` | Android only | both |
| A `POST` sent two times | must be prevented | cannot happen |
| Dropped headers, such as `Origin` | on OpenJDK | no |
| 401 with a body | body lost on OpenJDK | fine |
| TLS with host name check | each API level | API 24 and up |
| Proxy of the device | yes | by hand |
| `http://` rule of the app | obeyed | not checked |
| Kept connections, chunks, lengths | done by the platform | by hand |

- The choice is `HttpURLConnection`. Two templates have `minSdkVersion`
  21, and TLS with a host name check on a socket needs API 24
  (`setEndpointIdentificationAlgorithm`). The proxy and the security
  rules of the device also work with no code.
- `java.nio` is not a choice here. The `requests` functions are blocking
  in CPython too, so a `Selector` gives them nothing.
- Both ways block a thread. `HttpURLConnection` has no non-blocking mode.
  So a real event loop for `aiohttp` cannot use this module. See
  [the facts of `aiohttp-client`](../aiohttp-client/facts.md#why-our-asyncio-uses-real-threads).
- Decide again when `minSdkVersion` is 24 or higher, and there is an event
  loop.

## Constraints

- All Java calls exist since Android API 1.
- Use the names and the positional order of CPython. Do not add a
  function or a parameter that CPython `requests` does not have.
- Do not add a dependency. Tests run with no host `requests`.
- Run `touch Py2APK/stdlib` after each edit there.

## Non-Goals

Write these in `docs/not-covered.md`, with the first two at the top,
because they fail with no error message:

- Cookies. A `Session` does not keep the cookie of a login.
- `stream=True` and `iter_content`. The full body is in memory.
- `auth=`, `files=`, `cookies=`, `proxies=`, `verify=`, `cert=`,
  `hooks`, adapters, `PreparedRequest`, and a `(connect, read)` timeout.
- `deflate` and `br`. The body stays packed.
- `elapsed`, `apparent_encoding`, `links`, and `Response.request`.
- The exact text of CPython errors, and a Python traceback object.
- HTTP methods that the platform does not know.
- A second base class: `ConnectTimeout` is a `Timeout`, not also a
  `ConnectionError`. `JSONDecodeError` is a `ValueError`, not also a
  `RequestException`.

Good next goals, in this order: cookies in `Session`, `auth=(user,
password)` (the compiler has no `base64` module now), and a streamed
download to a file.

## Git Pin Points
- goal created: `77101cb`
- goal first verification passed: `856736e`
- goal last verification passed: `856736e`
