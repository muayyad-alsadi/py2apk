# Facts: Add callback-friendly asyncio runtime and background event loop

## Architectural Invariants & Constraints
- No async def main and no top-level asyncio.run requirement. The entry path is a synchronous Android/UI callback invoking an async def method (for example a click listener calling self.refreshWeather()); the call schedules background work and returns immediately without blocking the UI thread.
- The shared selector event loop starts lazily on the first loop/sleep/I/O/task use in a daemon background thread, supports thread-safe wakeup/callback posting, and stops cleanly without leaving non-daemon threads or blocking JVM exit.
- Use promise-runtime Promise/executor and nio-transport; never call blocking network I/O on the UI/main thread or selector thread. Document that current await bodies are thread-backed while the loop handles readiness/timers.
- Task settlement is exactly once, failures rethrow on await, fire-and-forget failures are observable through a deterministic error hook/callback, timers use monotonic time, and cancellation propagates safely.
- Keep runtime singletons through the existing static-holder/intrinsic pattern rather than mutable module globals; add exact runtime catalog/stub rows and touch Py2APK/stdlib.
- Avoid *args syntax in stdlib: gather takes a list/task collection; preserve source-located rejected forms and API-level minSdk 23 compatibility.
- Prove callback-driven dispatch with a UI-like listener test and JVM -Xverify:all tests; no public internet.

## File & Interface Contracts
- Relevant files:
  - `Py2APK/stdlib/asyncio.py`
  - `Py2APK/stdlib/py2apk.py`
  - `Py2APK/compiler_j/module.py`
  - `Py2APK/stdlib_cache.py`
  - `tests/test_asyncio_core.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`

## Git Pin Points
- goal created: `b482a6e`
