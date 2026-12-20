# Facts: Implement trivial aiohttp client requests and async with

## Current State (Verified)

- `ast.AsyncWith` is currently unsupported in `compiler_j`.
  `tests/test_async_await.py:268-272` and
  `tests/test_async_generators.py:334,347` assert
  `"unsupported statement AsyncWith"`.
- Sync `ast.With` is implemented in
  `Py2APK/compiler_j/exceptions.py` (`_with_statement`,
  `_with_items`, `_with_body`, `_emit_exit`) and walked in
  `Py2APK/compiler_j/generators.py:44` and
  `Py2APK/compiler_j/lambdas.py:967`.
- `ast.AsyncFor` is wired in `Py2APK/compiler_j/async_await.py:439,469`
  (`_AsyncMixin.STMT_HANDLERS`), `Py2APK/cli_compile.py:103`
  (`_RUNTIME_NODES`), and `Py2APK/compiler_j/lambdas.py:940`.
- `Py2APK/stdlib/asyncio.py` runs `async def` functions on a thread pool
  returning `Promise[T]` (there is no single-threaded event loop; see
  `docs/not-covered.md`).
- `Py2APK/stdlib/` has no `aiohttp.py`.
- `requests-client` (prerequisite goal) adds the missing API-1-safe
  `HttpURLConnection` / `URLConnection` / `OutputStream` methods to
  `Py2APK/stdlib_cache.py` and `ty-stubs/java/net.pyi`, and implements
  blocking HTTP request/response handling over `java.net.HttpURLConnection`.
- `Py2APK/stdlib/json.py` provides `loads(s: str) -> Object` and
  `dumps(obj: Object, indent: int | None = None) -> str`, and
  `compiler_j` supports dynamic subscripting on `Object` (e.g.
  `data["args"]`, `result["json"]`).

## Architectural Invariants & Constraints

- `async with` MUST only be allowed inside `async def` (reject inside
  synchronous `def` with a clear compile error, matching `async for`).
- `async with` MUST await `__aenter__()` and `__aexit__(exc_type, exc_value, traceback)`,
  run `__aexit__` on normal exit, exceptions, and early exits
  (`return`, `break`, `continue`), and suppress the exception only when
  the awaited `__aexit__` result is truthy.
- `aiohttp.request(...)`, `aiohttp.get(...)`, and `aiohttp.post(...)`
  are synchronous functions returning an async context manager (not
  coroutines themselves), matching CPython `aiohttp` so
  `async with aiohttp.request(...) as resp:` works without an extra
  `await`.
- Keep all Java APIs Android API 1+ compatible; do not introduce OkHttp
  or kotlin-stdlib dependencies for this goal.
- After editing any file under `Py2APK/stdlib/`, run
  `touch Py2APK/stdlib` so `stdlib_cache` rebuilds `stdlib_j/`.
- `just check` (`ty`) and `just lint` (`ruff`) MUST stay green.

## Non-Goals (Document in `docs/not-covered.md`)

- `ClientSession` connection pooling, `TCPConnector`, `ClientTimeout`
  objects, WebSockets, streaming chunked readers (`resp.content`),
  cookies, `FormData`, `aiohttp.web` server, and cancellation/event-loop
  cooperative multitasking.

## File & Interface Contracts

- Relevant files:
  - `Py2APK/compiler_j/async_await.py`
  - `Py2APK/compiler_j/exceptions.py`
  - `Py2APK/compiler_j/generators.py`
  - `Py2APK/compiler_j/lambdas.py`
  - `Py2APK/cli_compile.py`
  - `Py2APK/stdlib/aiohttp.py`
  - `tests/test_async_await.py`
  - `tests/test_async_generators.py`
  - `tests/test_aiohttp.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`

## Git Pin Points
- goal created: `77101cb`
