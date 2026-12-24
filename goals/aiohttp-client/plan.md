# Plan: Implement an aiohttp client on top of requests

Read [facts.md](facts.md) first. It has the measured behavior behind
each rule here.

Start when `async-pool`, `requests-client`, and `async-with` are done.

## Decided: real threads, not `java.nio` and not virtual threads

Do not change this in this goal. The reasons and the numbers are in
[facts.md](facts.md#why-our-asyncio-uses-real-threads).

| Choice | Why not now |
|---|---|
| `java.nio.channels.Selector` | Android cannot pause a method at `await`, and our compiler does not make a state machine for it yet. A callback of the selector has nothing to continue, so three of four threads still wait in `Promise.get()`. |
| A full event loop | It needs a state machine for `await`, as Kotlin has for `suspend`. It also needs non-blocking TLS and DNS, an HTTP reader in pieces, timers, wake-up, cancellation, backpressure, and the Android lifecycle. This is its own goal. |
| Virtual threads | Android does not have them, up to API 36. They are only in OpenJDK 21 and later. |
| `http_client.py` of the weather template | It also blocks a thread. It has no time limit, `POST`, redirects, or gzip, so we would write the HTTP code two times and gain nothing. |

What this means for the work here:

- Keep all calls of `requests` in one private function of `aiohttp.py`.
  An event loop must replace that function, and nothing else.
- Do not show a thread, a `Promise`, or a `requests` object in a public
  name.
- Use few `async def` calls inside `aiohttp.py`. A call that is not
  awaited at once goes to the queue of the pool.
- Make no thread and no executor in `aiohttp.py` or `requests.py`.

## Phase 1 — The compiler and `asyncio`

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `aiohttp`, `Promise`, and `__await__`. Record each query and its
      match count. Run `ripwire . --impact=_await_result`.
- [ ] `await session.get(url)`: in `_await_result`, when the class has an
      `__await__` method with a `Promise` result, wait for that result.
      Other classes keep the same error as now. Add both cases to
      `tests/test_async_await.py`.
- [ ] `asyncio.TimeoutError` is `java.net.SocketTimeoutException`, the
      same class as `TimeoutError`. The name lookup from
      `requests-client` must find it.

## Phase 2 — `Py2APK/stdlib/aiohttp.py`

- [ ] Exceptions, and what `requests` raises:

      | `requests` | `aiohttp` | Base |
      |---|---|---|
      | `Timeout` | `TimeoutError` | not a `ClientError` |
      | `ConnectionError` | `aiohttp.ClientConnectionError` | `aiohttp.ClientError` |
      | `SSLError` | `aiohttp.ClientSSLError` | `aiohttp.ClientConnectionError` |
      | `InvalidURL`, `MissingSchema` | `aiohttp.InvalidURL` | `aiohttp.ClientError` |
      | `TooManyRedirects` | `TooManyRedirects` | `aiohttp.ClientResponseError` |
      | other `RequestException` | `aiohttp.ClientError` | `Exception` |

      `ClientResponseError` has `status`, `message`, and `headers`.
      `ContentTypeError` extends it.
- [ ] `ClientTimeout(total: float | None = None)`. Zero and negative are
      `ValueError`, as in `requests`. The default of a
      session and of `aiohttp.request` is 300 seconds, so a server that
      sends nothing cannot hold a thread for all time. `total` is for the
      full request. Add a private limit to the read loop in `requests.py`:
      before each read, check the time that is left, also after a
      redirect. The docs say that one blocked read can add up to one more
      `total`.
- [ ] `ClientResponse`: `status`, `reason`, `ok`, `url`, `headers`,
      `content_type`, `history`, `await read()`,
      `await text(encoding=None)`, `await json()`, `release()`, `close()`,
      `raise_for_status()`, and `async with`.
      - `json(content_type="application/json")` raises `ContentTypeError`
        for another type. `application/problem+json` passes. `None` skips
        the check.
- [ ] The object that a request returns keeps a `Promise[ClientResponse]`
      that has started. `__aenter__` waits for it. `ClientSession` gives a
      class with `__await__`. `aiohttp.request` gives a class without it,
      as CPython does.
- [ ] `ClientSession(headers=None, timeout=None, raise_for_status=False)`:
      `request`, `get`, `post`, `put`, `patch`, `delete`, `head`,
      `options`, `headers`, `closed`, `await close()`, and `async with`.
      A header of the call wins. `timeout` is a `ClientTimeout`. `head`
      does not follow redirects. A request after `close()` raises
      `RuntimeError("Session is closed")`.
- [ ] Module level: `request` is the only function. Add no name that
      CPython `aiohttp` 3 does not have.
- [ ] Add `ty-stubs/aiohttp.pyi` with the names of this goal and the ones
      that `Py2APK/downloader.py` uses. Run `touch Py2APK/stdlib`.

## Phase 3 — Verification

- [ ] `tests/test_aiohttp.py` with a local `ThreadingHTTPServer`. Move the
      server of `tests/test_requests.py` to `tests/_compile_helpers.py`,
      and use it in both. The `requests` tests already cover bodies, URLs,
      redirects, and gzip. Test here only what `aiohttp` adds:
      - The example of goal.md, with the local server.
      - `async with` and `await` for `session.get`. `await
        aiohttp.request(...)` is a compile error.
      - `aiohttp.get(url)` and `aiohttp.post(url)` are compile errors.
        When the host `aiohttp` is installed, each public name of
        `Py2APK/stdlib/aiohttp.py` is also in the host module.
      - Two requests in `gather` are open at the same time: the server
        answers only after it has both.
      - `async with semaphore, session.get(url) as resp`, as in
        `Py2APK/downloader.py`.
      - Each row of the exception table, and `except
        asyncio.TimeoutError` for a slow server and for a server that
        sends one byte at a time.
      - `raise_for_status()`, the session option, the content-type error
        class, and `json(content_type=None)`.
      - An error in the body of `async with` goes out, and the session is
        closed.
- [ ] Count the threads of the JVM when 1, 10, and 100
      `async with session.get(url)` are started. Write the numbers in
      `evidence.md` and in `docs/asyncio-threads.md`. The number of pool
      threads is never more than the ceiling of `async-pool`, also with 100
      requests. So the server must answer each one, and not wait for all.
- [ ] Run the same checks against the host `aiohttp` when it is
      installed. Skip when it is not.
- [ ] Android check: one small app with the goal.md example, on an
      emulator, with `adb reverse` to the local server. If no device can
      start, write `Android: not run` in `evidence.md`.
- [ ] Docs: `docs/covered.md`, `docs/not-covered.md`, and the `java.net`
      part of `ROADMAP.md`. Replace `aiohttp is not bundled` in each
      place, and the advice to use `urlopen` or OkHttp for a time limit.
      Say to use `ClientSession`, or `aiohttp.request`, for `get` and
      `post`.
      Run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, `just test` with
      `tests/test_pythonic_types.py` and each test file of this goal, and
      `ripwire . --quality-delta --format=lines`. Do not run the full
      suite. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/aiohttp-client/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 4 — Closure

- [ ] Check all completed tasks in `goals/aiohttp-client/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/aiohttp-client/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify aiohttp-client --evidence=goals/aiohttp-client/evidence.md`,
      or `sila goals audit aiohttp-client`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
