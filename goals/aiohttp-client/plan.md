# Plan: Implement an aiohttp client on top of requests

Read [facts.md](facts.md) first. It has the measured behavior behind
each rule here. All goals that this one needs are done.

Do this goal before `async-suspend`. Both change
`Py2APK/compiler_j/async_await.py` and `Py2APK/stdlib/asyncio.py`, so do
not run them at the same time. The tests of this goal then protect the
harder one.

Rules for the work:

- Keep the network in `_exchange`, the seam in
  [facts.md](facts.md#decisions). Another goal must be able to replace it,
  and nothing else.
- Do not show a thread, a `Promise`, or a `requests` object in a public
  name.
- Make no thread and no executor in `aiohttp.py` or `requests.py`.

## Phase 1 — The compiler and `asyncio`

- [x] Run `sila prime` and record the time. Run `sila recall` for
      `aiohttp`, `Promise`, and `__await__`. Record each query and its
      match count. Run `ripwire . --impact=_await_result` and
      `--impact=_reexported_type`.
- [x] `await` on a class with `__await__`. Write one helper that turns the
      operand of `await` into a `Promise[T]`, and use it for the type and
      for the code:
      - `__await__` can have the result type `Promise[T]`, or
        `Generator[Any, None, T]` as in CPython.
      - `promise.__await__()` is the same `Promise`. So
        `return self.load().__await__()` works here and on CPython.
      - `gather(a, b)` and `gather(*items)` use the helper too.
      - Another class keeps the error of now.
- [x] `asyncio.TimeoutError` is the same class as `TimeoutError`.
      `_reexported_type` must also accept a Java class that exists. Test
      `except asyncio.TimeoutError` and
      `from asyncio import TimeoutError`. An unknown name, such as
      `asyncio.Nope`, stays an error.
- [x] `StopAsyncIteration` is the class that ends `async for`. Test a class
      with its own `__anext__` that raises it.

## Phase 2 — `Py2APK/stdlib/requests.py`

- [x] Split `_send_once`. The new part sends one request and gives back the
      raw reply, with the header lines as pairs. Private subclasses of
      `ConnectionError` say what happened: unknown host, no connection, no
      reply, or a cut body. The public behavior of `requests` stays.
- [x] Time limits: the new part takes a connect limit, a read limit, and a
      deadline. Before the connection and before each block, it calculates
      the time that is left. No time left is an error at once. It never
      gives 0 to Java. `_read_stream` reads blocks of 8192 bytes.
- [x] Add what both clients need:
      - Cookies: one `java.net.CookieManager` for each session, and
        `cookies=`. Read each `Set-Cookie` line by itself. First check with
        a small test that it works for `localhost`.
      - `auth=(user, password)`. Add `Py2APK/stdlib/base64.py` with
        `b64encode` and `b64decode`, because Android has
        `java.util.Base64` only since API 26.
      - `files=`: a `multipart/form-data` body in memory.
      - `proxies=`: with `URL.openConnection(Proxy)`. A proxy with a
        password is not supported.

## Phase 3 — `Py2APK/stdlib/aiohttp.py`

- [x] The exceptions of the table in
      [facts.md](facts.md#measured-cpython-aiohttp-3143), and
      `ClientResponseError` with `status`, `message`, and `headers`.
      `ContentTypeError` and `TooManyRedirects` extend it. A `total`
      timeout is `TimeoutError`. `ConnectionTimeoutError` and
      `SocketTimeoutError` extend `ServerTimeoutError`.
- [x] `ClientTimeout(total=None, connect=None, sock_read=None,
      sock_connect=None)`. `None`, 0, and a negative number mean no limit.
      The default of a session and of `aiohttp.request` is
      `total=300, sock_connect=30`. `total` is for the full request, with
      all redirects. The docs say that one blocked read can go past
      `total`, by not more than the time that was left when it started.
- [x] `_exchange`, and above it the redirect rules of `aiohttp`, not those
      of `requests`. `max_redirects` is 10. `Authorization` does not go to
      another host.
- [x] `ClientResponse`: `status`, `reason`, `ok`, `url`, `method`,
      `headers`, `cookies`, `content_type`, `charset`, `history`,
      `await read()`, `await text(encoding=None)`, `await json()`,
      `release()`, `close()`, `raise_for_status()`, and `async with`.
      - `headers` ignores the case of a name, and has `getall(name)`.
      - `history` has `ClientResponse` objects.
      - `json(content_type="application/json")` gives an `object`, as
        `requests` does. The rules for the type and for an empty body are
        in facts.
      - `content` has `read(n)`, `readline()`, `iter_chunked(n)`, and
        `iter_any()`, over the body in memory. The docs say so.
- [x] The object that a request returns keeps a `Promise[ClientResponse]`
      that has started. `__aenter__` waits for it. `ClientSession` gives a
      class with `__await__`. `aiohttp.request` gives a class without it,
      as CPython does. So `await aiohttp.request(...)` is a compile error
      here, and a `TypeError` in CPython.
- [x] `ClientSession(base_url=None, headers=None, cookies=None, auth=None,
      timeout=None, raise_for_status=False)`: `request`, `get`, `post`,
      `put`, `patch`, `delete`, `head`, `options`, `headers`, `closed`,
      `await close()`, and `async with`.
      - Each request takes `params`, `data`, `json`, `headers`, `cookies`,
        `auth`, `timeout`, `allow_redirects`, `max_redirects`,
        `raise_for_status`, and `proxy`. `aiohttp.request` takes the same.
      - `data` can be `str`, `bytes`, a `dict`, or `FormData`. `data` with
        `json` is a `ValueError`.
      - A header of the call wins. `head` does not follow redirects.
      - `ClientSession(timeout=5)` is an error, as in CPython.
      - Cookies are kept, but not for an IP address.
      - A request after `close()` raises
        `RuntimeError("Session is closed")`.
- [x] `BasicAuth(login, password="")`, and `FormData` with
      `add_field(name, value, filename=None, content_type=None)`.
- [x] Module level: `request` is the only function. Add no name that
      CPython `aiohttp` 3 does not have.
- [x] Add `ty-stubs/aiohttp.pyi` with the names of this goal and the ones
      that `Py2APK/downloader.py` uses. Run `touch Py2APK/stdlib`.
- [x] Repair two faults in
      `templates/weather_builtin/src/__PACKAGE__/http_client.py`: a body
      that is shorter than `Content-Length` is an `OSError`, and `Host` has
      the port when it is not 80 or 443.

## Phase 4 — Verification

- [x] `tests/test_aiohttp.py` with a local `ThreadingHTTPServer`. Move the
      server of `tests/test_requests.py` to `tests/_compile_helpers.py`,
      and use it in both. The `requests` tests already cover bodies, URLs,
      and gzip. Test here only what `aiohttp` adds:
      - The example of goal.md, with the local server.
      - `async with` and `await` for `session.get`. `await
        aiohttp.request(...)`, `aiohttp.get(url)`, and `aiohttp.post(url)`
        are compile errors.
      - Two requests in `gather`, with and without `*`, are open at the
        same time: the server answers only after it has both.
      - `async with semaphore, session.get(url) as resp`, as in
        `Py2APK/downloader.py`.
      - Each row of the error table and of the redirect table, the limit of
        10, and a loop of redirects.
      - `except asyncio.TimeoutError` for a slow server, for a server that
        sends one byte at a time, and for slow redirects that are too long
        only together. `total=0` has no limit.
      - `raise_for_status()`, the session option, and each `json` rule.
      - A login: the server sets two cookies, one with `Expires`. The next
        request sends both. An IP address sends none.
      - `BasicAuth`, `FormData` with a file, `base_url`, and `proxy`.
      - An error in the body of `async with` goes out, and the session is
        closed.
- [x] In `tests/test_requests.py`: cookies, `auth=`, `files=`, and
      `proxies=`. `b64encode` and `b64decode` print the same on CPython.
- [x] Run the same programs against the host `aiohttp` when it is
      installed, and check that each public name of
      `Py2APK/stdlib/aiohttp.py` is in the host module. Skip when it is not
      installed. Skip `patch` on the JVM, and test it on the emulator.
- [x] Count the pool threads when 1, 10, and 100
      `async with session.get(url)` are started. The number is never more
      than the ceiling. The server must answer each one, and not wait for
      all. Write the numbers in `evidence.md` and in
      `docs/asyncio-threads.md`.
- [x] Android check: one small app with the goal.md example and `patch`,
      with `adb reverse` to the local server. Start the emulator with API
      35, and also the one with API 23. Write `Android: not run` only with
      the error text of the emulator.
- [x] Docs: `docs/covered.md`, `docs/not-covered.md`, and the `java.net`
      part of `ROADMAP.md`, which says that `aiohttp` can map to
      kotlin-stdlib. Replace `aiohttp is not bundled` in each place, and
      the advice to use `urlopen` or OkHttp for a time limit. Remove
      `asyncio.TimeoutError` and the new parts of `requests` from the lists
      of missing names.
      Run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [x] Run `just check`, `just lint`, `just test` with
      `tests/test_pythonic_types.py`, `tests/test_templates_compile.py`,
      and each test file of this goal, and
      `ripwire . --quality-delta --format=lines`. Do not run the full
      suite. Fix all failures.
- [x] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/aiohttp-client/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [x] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 5 — Closure

- [x] Check all completed tasks in `goals/aiohttp-client/plan.md`.
- [x] Run `sila gate` before the commit.
- [x] Commit with `(goals/aiohttp-client/goal.md)` under `feat:`.
- [x] Certify: `sila goals certify aiohttp-client --evidence=goals/aiohttp-client/evidence.md`,
      or `sila goals audit aiohttp-client`.
- [x] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
