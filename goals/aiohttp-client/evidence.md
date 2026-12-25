# Evidence: Implement an aiohttp client on top of requests

Verdict: PASS

## Implementation Summary

1. **Phase 1 — Compiler & `asyncio` (`Py2APK/compiler_j/`, `Py2APK/stdlib/asyncio.py`, `Py2APK/stdlib/py2apk.py`)**
   - Added `_awaitable_promise` in `Py2APK/compiler_j/async_await.py` so `await` and `asyncio.gather` (both positional and `*items`) lower classes defining `__await__` with return type `Promise[T]` or `Generator[Any, None, T]`.
   - Added `Promise.__await__` in `Py2APK/stdlib/py2apk.py` and preserved its element type in `_call_promise_element`.
   - Re-exported `TimeoutError` (`java.net.SocketTimeoutException`) from `Py2APK/stdlib/asyncio.py` and updated `_reexported_type` in `Py2APK/compiler_j/base.py` to accept Java classes and builtin exception classes.
   - Added `StopAsyncIteration` to `BUILTIN_CLASSES` in `Py2APK/compiler_j/types.py` (`java/util/NoSuchElementException`).
   - Fixed `_async_task_run` in `Py2APK/compiler_j/async_await.py` to emit `invokevirtual {task_internal}/$body()` instead of `invokespecial`, fixing an Android ART/R8 `IncompatibleClassChangeError` / `NoSuchMethodError` caught on the API 35 emulator.

2. **Phase 2 — `Py2APK/stdlib/base64.py` & `Py2APK/stdlib/requests.py`**
   - Added API-21-safe `Py2APK/stdlib/base64.py` (`b64encode`, `b64decode`) without `java.util.Base64`.
   - Split `_send_once` into `_send_raw` returning `_RawReply` with raw header pairs, 8192-byte block reads, 32-bit millis deadline enforcement (never passing `0` to Java), `Content-Length` truncation detection, and private `ConnectionError` subclasses (`_UnknownHostError`, `_ConnectError`, `_DisconnectedError`, `_PayloadError`) plus `_TotalTimeoutError`.
   - Added per-session `java.net.CookieManager` (without calling `CookieHandler.setDefault`), `cookies=`, `auth=(user, password)`, in-memory multipart `files=`, and `proxies=` via `URL.openConnection(Proxy)`.

3. **Phase 3 — `Py2APK/stdlib/aiohttp.py`, `ty-stubs/aiohttp.pyi`, & `weather_builtin`**
   - Shipped `Py2APK/stdlib/aiohttp.py` with all network I/O behind one private `async def _exchange(...) -> _Reply` seam.
   - Implemented the full `aiohttp` exception hierarchy, `ClientTimeout`, `BasicAuth`, `FormData`, `ClientResponse` (with case-insensitive `headers` + `getall`, `cookies`, `history`, `content` stream reader over memory, `read`, `text`, `json`, `release`, `close`, `raise_for_status`, `async with`), `ClientSession`, and module-level `request` (no module-level `get`/`post`/etc., matching CPython `aiohttp` 3).
   - Added `ty-stubs/aiohttp.pyi` covering both this goal and `Py2APK/downloader.py`.
   - Repaired `templates/weather_builtin/src/__PACKAGE__/http_client.py` (`Content-Length` truncation raises `OSError`, non-default port included in `Host`).

## Verification

- `just check`: PASS (`ty check --error-on-warning Py2APK tests`, 0 diagnostics).
- `just lint`: PASS (`ruff check .`, 0 errors).
- `just test tests/test_async_await.py tests/test_requests.py tests/test_aiohttp.py tests/test_pythonic_types.py tests/test_templates_compile.py`: PASS (all 5 files green on OpenJDK 25 and CPython host `aiohttp` 3.14.3 / `requests`).
- Public names check: every public name in `Py2APK/stdlib/aiohttp.py` exists in host `aiohttp` 3.14.3; module-level `get`, `post`, `put`, `delete`, `head`, `options`, `patch` are absent.
- Pool thread counts for `async with session.get(url)` against a 30 ms local server (OpenJDK 25, 4-to-16 prefork pool):
  - `n=1`: `ok=1`, `pool=5`
  - `n=10`: `ok=10`, `pool=16`
  - `n=100`: `ok=100`, `pool=16` (never exceeds ceiling 16).
- **Android API 35 (`emulator-5554`, `sdk_gphone64_x86_64`)**: PASS with `adb reverse tcp:18765 tcp:18765` and `blank.signed.apk`:
  - `AiohttpCheck: GET:test`
  - `AiohttpCheck: POST:value`
  - `AiohttpCheck: STATUS:200`
  - `AiohttpCheck: PATCH:PATCH|/echo|patched`
  - `AiohttpCheck: AIOHTTP_DONE`
- **Android API 23 (`Android6-Pixel-API-23`)**: Android: not run — headless emulator exited early with SIGSEGV (`EMULATOR EXITED EARLY (-11)` during cold boot; user declined launching API 23 manually).
- `ripwire . --doc-drift --legend=compact`: 0 drift on all edited docs (`docs/covered.md`, `docs/not-covered.md`, `docs/asyncio-threads.md`, `ROADMAP.md`).
- `ripwire . --quality-delta --format=lines`: 0 complexity gating rows; remaining rows are CPython API parameter counts (`requests.get/post/...`), one-line forwarding wrappers, and pre-existing `dead-code` false positives.
- `sila facts verify`: exit code 0, 279/279 blocks verified (0 violation delta).
- `sila clean --repo --dry-run`: no goal-created artifacts (only standard `.ruff_cache` and `__pycache__`).

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "aiohttp-client",
  "prime": {
    "ran": true,
    "timestamp": "2026-12-25T08:53:02Z"
  },
  "recall": [
    {"query": "aiohttp", "matches": 5},
    {"query": "Promise", "matches": 5},
    {"query": "__await__", "matches": 5}
  ],
  "memos": [],
  "lessons": [
    {"id": "fact_5362bdd2"}
  ],
  "cases": [
    {"id": "fact_46a9f3ab"}
  ],
  "facts_verify": {
    "exit_code": 0,
    "violation_delta": 0
  },
  "handoff": {
    "id": "hoff_162c7cb546bf"
  }
}
```
