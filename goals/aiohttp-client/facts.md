# Facts: Implement an aiohttp client on top of requests

Checked again on 2026-12-25, at commit `eab4ad8`: after `async-with`,
`requests-client`, and `async-pool`. The compiler facts come from probes on
OpenJDK 25.0.5.1. The library facts come from the real `aiohttp` 3.14.3.

## Measured: the compiler

- `async with` compiles, also with two items:
  `async with semaphore, C() as value`.
- `await` on a class that has `__await__` is refused:
  `await requires a Promise or Future`. `_await_result` in
  `Py2APK/compiler_j/async_await.py` makes this error. The method itself
  compiles, with the result type `Promise[T]`.
- `gather` is not a function. `_await_all` and `_await_each` put each item
  in its own `await`, so `gather` refuses the same class.
- `asyncio.TimeoutError` is a compile error:
  `unknown type 'asyncio.TimeoutError'`. `_reexported_type` in
  `Py2APK/compiler_j/base.py` accepts only a class of the project, and not
  a Java class. `TimeoutError` alone works. It is
  `java.net.SocketTimeoutException`.
- `StopAsyncIteration` is a compile error: `unknown local`. So a class
  with its own `__anext__` cannot be the same file for CPython. An async
  generator ends with `java.util.NoSuchElementException`.
- Two modules can have a class with the same name.
  `aiohttp.InvalidURL` and `requests.InvalidURL` stay apart.

## Measured: CPython `aiohttp` 3.14.3

**Requests**

- The module has `request`. It does not have `get`, `post`, `put`,
  `delete`, `head`, `options`, or `patch`. `ClientSession` has them all.
- `await session.get(url)` works, and so does
  `gather(session.get(a), session.get(b))`. `await aiohttp.request(...)`
  raises `TypeError`.
- `data=` together with `json=` raises `ValueError`.
- After `close()`, a request raises `RuntimeError("Session is closed")`.
- `release()` and `close()` of a response are not async. `close()` of a
  session is.
- `BasicAuth("u", "p")` sends `Authorization: Basic dTpw`.
- A session keeps cookies. It does not keep them for a host that is an IP
  address. So a cookie test must use `localhost`, and not `127.0.0.1`.

**Time limits**

- The default is `ClientTimeout(total=300, sock_connect=30)`.
- `total=0` and `total=-1` mean no limit. They are not an error.
- `ClientSession(timeout=5)` raises `ValueError`.
- A `total` timeout raises `TimeoutError`. It is **not** a `ClientError`.
- `sock_connect` and `sock_read` raise `ConnectionTimeoutError` and
  `SocketTimeoutError`. Both are a `ServerTimeoutError`, which is a
  `ClientError` **and** a `TimeoutError`.

**Redirects.** The limit is 10, and then `TooManyRedirects`.

| Status | `POST` | `PUT`, `DELETE` |
|---|---|---|
| 301, 302 | becomes `GET`, no body | stays, with its body |
| 303 | becomes `GET`, no body | becomes `GET`, no body |
| 307 | stays, with its body | stays, with its body |

`requests` is different: 302 makes each method a `GET`, and the limit is
30. `history` has objects of `ClientResponse`.

**Errors**

| What happens | Class | Bases |
|---|---|---|
| Refused connection | `ClientConnectorError` | `ClientOSError`, `ClientConnectionError`, `ClientError` |
| Unknown host | `ClientConnectorDNSError` | `ClientConnectorError` |
| TLS | `ClientSSLError` | `ClientConnectorError` |
| Server closes, no reply | `ServerDisconnectedError` | `ServerConnectionError`, `ClientConnectionError` |
| Body is cut | `ClientPayloadError` | `ClientError` |
| `"nohost"`, `"http://"` | `InvalidURL` | `ClientError` |
| `"ftp://x/"` | `NonHttpUrlClientError` | `ClientError` |

**Body**

- `await resp.json()` on `text/html`, or with no `Content-Type`, raises
  `ContentTypeError`. `application/problem+json` passes.
  `json(content_type=None)` skips the check. An empty body gives `None`.
- With no `Content-Type`, `resp.content_type` is
  `application/octet-stream`.

## Traps in `requests.py`

- **A limit of 0 means no limit in Java.** This is true for
  `setConnectTimeout` and `setReadTimeout`. So a remaining time of 0 must
  be an error, and never go to Java.
- `_read_stream` reads one byte in each turn. A look at the clock for each
  byte is slow. Read blocks.
- `_send_with_redirects` gives each hop the full time again.
- `ConnectionError` is one class for "no connection", "no reply", and "the
  body is cut". `aiohttp` has a class for each.
- `_read_headers` joins equal names with `", "`. A cookie has a comma in
  `Expires`, so two joined `Set-Cookie` lines cannot be split again.
- `HttpURLConnection` on OpenJDK refuses `PATCH`. Android accepts it.
- `HttpURLConnection` turns a `GET` with a body into a `POST`. So it stays
  refused.

## Why our asyncio uses real threads

[docs/asyncio-threads.md](../../docs/asyncio-threads.md) has the study, the
numbers, and the options. In short:

- Android has no virtual threads, and no way to pause a method.
- `async-pool` is done. The pool has 4 ready threads, a ceiling of 16, and
  a queue. `await` of an `async def` stays on its thread.
- So this goal uses `requests`, which blocks one pool thread for each open
  request. `async-suspend` moves this call to an I/O pool. `async-nio`
  replaces it with a `Selector`.

## Decisions

- **The seam is one hop.** One private function of `aiohttp.py` sends one
  request and gives back one raw reply:
  `async def _exchange(method, url, headers, body, limits) -> _Reply`.
  `_Reply` has the status, the reason, the header lines as pairs, and the
  raw body. Redirects, cookies, `auth`, gzip, and errors are above it. So
  `async-suspend` and `async-nio` change this function, and nothing else.
- **No second copy of HTTP code.** `aiohttp.py` uses the helpers of
  `requests.py`, such as `_prepare_url`, `_prepare_body`,
  `_resolve_location`, and `_should_strip_auth`.
- **Start:** a request starts at the call, as each `async def` does here.
  So `gather(session.get(a), session.get(b))` runs both at the same time.
- **Body:** the full body is read before `__aenter__` returns. The
  connection is free at that time, so a lost response does not leak it.
- **Names:** each public name exists in CPython `aiohttp` 3. The user
  decided on 2026-12-20 that there is no module-level `get` or `post`,
  because the real module does not have them.
- **One base class.** Java allows only one. `ServerTimeoutError` extends
  the class of `TimeoutError`, so `except TimeoutError` works, and `except
  aiohttp.ClientError` does not catch it. `InvalidURL` is not a
  `ValueError`. Write both in `docs/not-covered.md`.
- **`requests` gets the same parts.** Cookies, `auth=`, `files=`, and
  `proxies=` need the same helpers, so both clients get them in this goal.

## Constraints

- All Java calls exist since API 21. `java.util.Base64` needs API 26, so
  it cannot be used. `java.net.CookieManager` is there since API 9.
- Never call `CookieHandler.setDefault`. It changes the full process.
- Tests run with no host `aiohttp` and no host `requests`.
- Do not add a dependency, such as OkHttp or kotlin-stdlib.
- `Py2APK/downloader.py` uses the host `aiohttp`. It does not change. `ty`
  reads `ty-stubs/` first, so the new stub must have what that file uses.
- Run `touch Py2APK/stdlib` after each edit there.

## Non-Goals

Each one has its place or its reason. Write them in
`docs/not-covered.md`.

| Not here | Where, or why |
|---|---|
| `wait_for`, `timeout`, `task.cancel()` | `async-suspend`. A blocked thread cannot stop at an `await` |
| A body that is read in pieces from the network | `async-nio`. An open body holds its thread now |
| `ws_connect` | `async-nio`. A long connection holds its thread now |
| `TCPConnector(limit=...)` | `async-nio`. Now the ceiling of the pool is the limit |
| Module-level `get`, `post`, and the others | Never. CPython does not have them |
| A server | Never. An Android app is a client |
| `ssl=False`, `verify=False` | Never. It accepts each certificate |
| `GET` with a body | Never. `HttpURLConnection` sends a `POST` |
| `yarl.URL` | Never. `resp.url` is a `str`, and `str(resp.url)` works on both |
| `RequestInfo`, `TraceConfig`, a Python traceback object | Never. No value for an app |

## Git Pin Points
- goal created: `77101cb`
- plan revised: `a84d388`
- plan checked against the code after `async-pool`: `eab4ad8`
