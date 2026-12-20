# Plan: Implement simple requests HTTP client over HttpURLConnection

Read [facts.md](facts.md) first. It has the measured behavior behind
each rule here.

**Decided:** the transport is `HttpURLConnection`, which blocks. Do not
change to `java.nio` or to HTTP on sockets in this goal. The comparison is
in [facts.md](facts.md).

## Phase 1 — Catalog, stubs, and the name fix

- [x] Run `sila prime` and record the time. Run `sila recall` for
      `HttpURLConnection` redirects, timeouts, and a request sent two times. Record
      each query and its match count.
- [x] Add these rows to `Py2APK/stdlib_cache.py`, and the same members to
      `ty-stubs/java/net.pyi`. Mark the results that can be null.
      - Classes `java/net/SocketTimeoutException`,
        `java/net/ProtocolException`, and
        `javax/net/ssl/SSLException`. Each extends
        `java/io/IOException`.
      - `SocketTimeoutException.<init>(String)`. `aiohttp-client` needs
        it to raise `TimeoutError`.
      - `URL.<init>(URL, String)`, to read a relative `Location`.
      - `URLConnection`: `connect()`, `setDoOutput(Z)`,
        `getOutputStream()`, `getHeaderFieldKey(I)`, `getHeaderField(I)`.
      - `HttpURLConnection`: `setRequestMethod(String)`,
        `setInstanceFollowRedirects(Z)`,
        `setFixedLengthStreamingMode(I)`, `getErrorStream()`,
        `getResponseMessage()`.
- [x] Fix `_resolve_type_name_raw` in `Py2APK/compiler_j/base.py`. Run
      `ripwire . --impact=_resolve_type_name_raw` first.
      - `requests.exceptions.Timeout` finds the class when
        `requests/exceptions` is a known module, also with only
        `import requests`.
      - A name that does not exist in a known Python module is a compile
        error with the file and the line. A nested Java class, such as
        `Map.Entry`, still works.
      - Test both, and test `except asyncio.Nope`.

## Phase 2 — The module

- [x] `Py2APK/stdlib/requests/exceptions.py`: the exception classes.
      `RequestException` extends `IOException`, so `except OSError`
      works. `HTTPError` has `response`. Re-export `JSONDecodeError`
      from `json`. Import each name in `requests.py`. Add
      `Py2APK.stdlib.requests` to `packages` in `pyproject.toml`.

      | Base | Classes |
      |---|---|
      | `RequestException` | `HTTPError`, `ConnectionError`, `Timeout`, `TooManyRedirects`, `InvalidURL`, `MissingSchema`, `InvalidSchema` |
      | `ConnectionError` | `SSLError` |
      | `Timeout` | `ConnectTimeout`, `ReadTimeout` |

      If `HTTPError.response` makes an import cycle that does not
      compile, define `HTTPError` in `requests.py` and re-export it.
      All import forms must still work.
- [x] `CaseInsensitiveDict`: keeps the case of the names, and ignores it
      in a lookup. It has `[]`, `in`, `get`, `update`, `keys`, `items`,
      `len`, and `for`.
- [x] URL: no scheme is `MissingSchema`, a scheme other than `http` and
      `https` is `InvalidSchema`, and no host is `InvalidURL`. Add
      `params` before the `#` part, after a `?` or `&`. Skip a `None`
      value. Repeat the key for a list value. Then apply `quote` with
      the safe set from facts.
- [x] Body:
      - `data` that is not empty wins over `json`. `dict` is form text,
        `str` is UTF-8, and `bytes` goes as it is. Any other type is a
        `RequestException`.
      - Set `Content-Type` for a form and for JSON only, and never
        replace the header of the caller.
      - A body with `GET` or `HEAD` is a `RequestException`. Without this
        check, Java changes the method to `POST`.
- [x] One exchange, with `setInstanceFollowRedirects(False)`:
      - `timeout` is `float | None`, in seconds. Zero and negative are
        `ValueError`. Round up to at least 1 ms.
      - Send `Accept-Encoding: gzip` when the caller sets none. This also
        stops the hidden unpacking in Android. Unpack when the answer
        says `gzip` and the body is not empty.
      - For a body, call `setFixedLengthStreamingMode(len(body))`, so
        that Java does not send it again. Use an empty body for `POST`,
        `PUT`, and `PATCH` with no data.
      - Read all headers by index from 0, until the name and the value are
        both null. The name of the status line is null, so skip it. Join
        a repeated header with `", "`, as CPython does.
      - Read the body to its end from `getInputStream()`, or from
        `getErrorStream()` for 400 and up. A null stream is an empty body.
      - Close the streams. Call `disconnect()` after an error only.
      - Map the errors:

        | Java error | Raise |
        |---|---|
        | `SocketTimeoutException` in `connect()` | `ConnectTimeout` |
        | `SocketTimeoutException` later | `ReadTimeout` |
        | `SSLException` | `SSLError` |
        | `ProtocolException` from `setRequestMethod` | `RequestException` |
        | other `IOException` | `ConnectionError` |
        | bad gzip data | `RequestException` |

- [x] `Response`: the attributes in goal.md.
      - `encoding` comes from the `charset` in `Content-Type`, or is
        `utf-8`. A change to `encoding` changes `text`. A wrong byte in
        `text` becomes the replacement character, and is not an error.
      - `json()` reads `content` as UTF-8, with no look at `encoding`.
      - `ok` is `status_code < 400`. `repr` is `<Response [200]>`.
      - `raise_for_status()` raises `HTTPError` with `response` set for
        400 to 599.
      - `close()` can be called two times. `__exit__` does not stop an
        error.
- [x] Add `ty-stubs/requests/__init__.pyi` and
      `ty-stubs/requests/exceptions.pyi`, so that `just check` does not
      need a host `requests`.
- [x] Run `touch Py2APK/stdlib`.

## Phase 3 — Redirects and the public API

- [x] Redirects, in `requests` itself: for 301, 302, 303, 307, and 308
      with a `Location`.
      - 302 and 303 change each method to `GET`, but `HEAD` stays. 301
        changes only `POST` to `GET`. 307 and 308 keep the method and the
        body. This is `Session.rebuild_method` of CPython `requests`.
      - When the method becomes `GET`, drop the body, `Content-Type`, and
        `Content-Length`.
      - Drop `Authorization` when the host, the port, or the scheme
        changes. Only `http` to `https` on the same host, with default
        ports, keeps it.
      - Check the new URL with the same URL rules. `file:` must fail.
      - After 30 redirects, raise `TooManyRedirects`. Put the earlier
        answers in `history`.
- [x] The module functions and `Session`. Follow the positional order of
      CPython: `request(method, url, params, data, headers, ...)`,
      `get(url, params, ...)`, and `post(url, data, json, ...)`. `head`
      has `allow_redirects=False`. A header of the call wins over a
      header of the session. `session()` returns `Session()`.
- [x] Run `touch Py2APK/stdlib`.

## Phase 4 — Verification

- [x] `tests/test_requests.py`: use tables, and a local
      `ThreadingHTTPServer` on `127.0.0.1` that echoes the request. The
      JVM tests skip only when the JDK or Jasmin is missing. Compare with
      fixed expected text. Cover:
      - Each module function and each `Session` function, with `params`,
        `headers`, and each body type. Check what the server got.
      - The URL row and the body rows from facts.
      - Redirects: each code with `GET`, `POST`, and `PUT`,
        `allow_redirects=False`, the default of `head`, a relative
        `Location`, a loop, `history`, the final `url`, and
        `Authorization` dropped for another port.
      - The server closes with no answer to a `POST`: the server counts
        **one** request, and the program gets `ConnectionError`.
      - gzip, an empty gzip `HEAD`, 204, a `charset` that is not UTF-8,
        and two headers with the same name.
      - 404 and 500 with a readable body, then `raise_for_status()`.
      - Each row of the two error tables, caught by its own name, by
        `requests.exceptions.<name>`, and by `RequestException`.
      - `patch` on the JVM raises `RequestException`.
      - The wheel has `Py2APK/stdlib/requests/exceptions.py`.
- [x] Run the same checks against the host `requests` when it is
      installed, and skip when it is not. This proves that the expected
      text is the CPython result.
- [x] Android check: build one small app that calls `get`, `patch`, a
      302 after `PUT`, and a 307 after `POST`. Run it on an emulator with
      `adb reverse` to the local server. If no device can start, write
      `Android: not run` in `evidence.md`, and do not claim that `patch`
      is tested.
- [x] Docs: `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`.
      Tell the reader:
      - The manifest needs `android.permission.INTERNET`.
      - A call on the main thread raises `NetworkOnMainThreadException`.
        It is not a `RequestException`. Show a call in an `async def`.
      - Android 9 and later block `http://` by default.
      - With no `timeout`, a call can wait with no end.
      - `py2apk check` needs the host package to know the types:
        `python3 -m pip install requests`.
      - The non-goals from facts, in the order given there.

      Run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [x] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [x] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/requests-client/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [x] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 5 — Closure

- [x] Check all completed tasks in `goals/requests-client/plan.md`.
- [x] Run `sila gate` before the commit.
- [ ] Commit with `(goals/requests-client/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify requests-client --evidence=goals/requests-client/evidence.md`,
      or `sila goals audit requests-client`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
