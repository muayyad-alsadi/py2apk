# Plan: Implement trivial aiohttp client requests and async with

## Phase 1 — `async with` (`ast.AsyncWith`) Lowering in `compiler_j`

- [ ] Register `ast.AsyncWith` in `Py2APK/cli_compile.py`
      (`_RUNTIME_NODES`), `Py2APK/compiler_j/async_await.py`
      (`_AsyncMixin.STMT_HANDLERS`), `Py2APK/compiler_j/lambdas.py`
      (`_walk_assignments`), and `Py2APK/compiler_j/generators.py`
      (`_yield_in_loop`).
- [ ] Implement an async-with statement handler in
      `Py2APK/compiler_j/async_await.py` (mirroring `_with_statement` in
      `Py2APK/compiler_j/exceptions.py`):
      - Reject `async with` outside `async def`.
      - Evaluate context expression (require object type), resolve
        `__aenter__` (0 args, returning `Promise[T]`) and `__aexit__`
        (3 args, returning `Promise[bool]` or `Promise[Object]`).
      - Invoke `__aenter__()` and await the returned `Promise`, binding
        the optional `as name` target (reject non-name targets).
      - Open a cleanup region so normal exit, `return`, `break`,
        `continue`, and thrown `Throwable` all invoke and await
        `__aexit__`, suppressing exceptions only if the awaited result is
        truthy.
      - Support multiple `withitem` entries in one `async with` header.
- [ ] Update `tests/test_async_await.py` and
      `tests/test_async_generators.py`: replace the obsolete
      `"unsupported statement AsyncWith"` expectations with rejection
      outside `async def` and positive JVM round-trip tests (normal exit,
      exception propagation, exception suppression, early `return`,
      multiple items).

## Phase 2 — Packaged `Py2APK/stdlib/aiohttp.py`

- [ ] Implement `ClientError`, `ClientResponseError`, and
      `ClientConnectionError` exceptions.
- [ ] Implement `ClientResponse` with `status`, `reason`, `url`,
      `headers`, `async def read() -> bytes`,
      `async def text(encoding: str = "utf-8") -> str`,
      `async def json() -> Object`, `async def release() -> None`,
      `def close() -> None`, `def raise_for_status() -> None`, and
      `__aenter__` / `__aexit__`.
- [ ] Implement `_RequestContextManager` with `async def __aenter__() -> ClientResponse`
      and `async def __aexit__(...) -> bool` executing the HTTP request
      asynchronously via Py2APK's thread-backed `asyncio` runtime and
      reusing the `HttpURLConnection` request/response logic from
      `requests-client`.
- [ ] Expose module-level `request(method, url, params=None, data=None, json=None, headers=None, timeout=None, allow_redirects=True)`,
      `get(url, ...)`, and `post(url, ...)` returning
      `_RequestContextManager`.
- [ ] Run `touch Py2APK/stdlib` after creating/editing stdlib files.

## Phase 3 — Verification, Docs & Evidence

- [ ] Add `tests/test_aiohttp.py` with local `http.server` JVM + CPython
      parity tests covering:
      - `async with aiohttp.request("GET", url, params={"q": "test"}) as resp:`
        followed by `data = await resp.json()` and `data["args"]`.
      - `async with aiohttp.request("POST", url, json={"key": "value"}) as resp:`
        followed by `result = await resp.json()` and `result["json"]`.
      - `aiohttp.get(url, ...)` and `aiohttp.post(url, ...)` with
        `await resp.text()`, `await resp.read()`, `resp.status`, and
        `resp.headers`.
      - Error paths (4xx/5xx `raise_for_status()`, invalid URL scheme,
        exception inside `async with` body still closes/releases response).
- [ ] Update `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`,
      then run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Write `goals/aiohttp-client/evidence.md` with a standalone
      `Verdict: PASS` line and a `sila/memory-writes/v1` block.

## Phase 4 — Attribution & Registry Closure

- [ ] Check all completed tasks in `goals/aiohttp-client/plan.md`.
- [ ] Commit with `(goals/aiohttp-client/goal.md)` under `feat:`.
- [ ] Certify via `sila goals certify aiohttp-client --evidence=goals/aiohttp-client/evidence.md`
      or `sila goals audit aiohttp-client`.
- [ ] Run `sila goals` to reconcile `goals/README.md`, commit receipts,
      and verify `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and clean
      `git status`.
