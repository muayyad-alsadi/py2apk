# Evidence: A fast async pool: ready threads, a ceiling, no deadlock

Verdict: PASS

## Implementation Summary

1. **Phase 1 — Same-thread `await`, `super()`/inherited async fixes, UI guard**
   - Recorded `async_defs: set[str]` on `LocalType` in `Py2APK/compiler_j/types.py`,
     `Py2APK/compiler_j/indexer.py`, and `Py2APK/compiler_j/module.py` (excluding
     normal `def` returning `Promise` and async generators).
   - Fixed `_normalize_single_class_bases` in `indexer.py`, `_type_of_call` in
     `calls.py` for `super().m()`, and `_owner_chain` / `_promises_for_owner` in
     `async_await.py` so `await super().m()`, `super().m() + 10`, and
     `await self.m()` on inherited methods work across 3 levels and modules.
   - Emitted `m$direct` alongside each `async def` (including packaged stdlib)
     calling the task class's `$body()` directly with no `Promise` or queue;
     `run()` calls `invokespecial $body()` so `super().m()` never loops.
   - Emitted `m$direct` override bridges in `module.py` / `async_await.py` when
     a normal `def` returning `Promise` replaces an inherited `async def`.
   - Routed `await m(...)` to `m$direct` for known `async def` calls while
     keeping `_Run` (`asyncio.run`) on a pool thread via `Promise.get()`.
   - Added cached `android.os.Looper` reflection in `py2apk$LooperHolder`
     (`module.py` / `runtime.py`) and `check_not_ui_thread` / `check_run_thread`
     in `Py2APK/stdlib/py2apk.py`, checking before `asyncio.run(f())` evaluates
     `f()`, before unfinished `Promise.get()`, and before unfinished `Future.get()`.
   - Added `tests/idioms/await_chain.py` (matches CPython byte-for-byte on JVM)
     and committed Phase 1 separately at `b972fc4`.

2. **Phase 2 — Bounded 4-to-16 prefork pool, waiter help, direct `async for`, reaper**
   - Built `py2apk$ExecutorHolder` in `Py2APK/compiler_j/module.py` with named
     constants (`ASYNC_POOL_READY = 4`, `ASYNC_POOL_MAX = 16`,
     `ASYNC_POOL_IDLE_MS = 60000`, `ASYNC_POOL_STACK_BYTES = 8 MiB`),
     `py2apk$PoolThread` (`py2apk-N` daemon threads, 8 MiB stack),
     `py2apk$PoolQueue` (`LinkedTransferQueue` overriding `offer` -> `tryTransfer`),
     `py2apk$PoolReject` (puts refused tasks into the same queue), and
     `py2apk$WarmUp` (starts 1 thread from `<clinit>` that prestarts the rest
     without blocking class loading).
   - Added `py2apk.pool.max` and `py2apk.pool.idle_ms` system property overrides
     read once at pool creation, with `core = min(4, max)`.
   - Emitted `py2apk.warm_pool()` in `<clinit>` only for non-stdlib classes and
     modules containing `async def` / async generators, preserving static fields.
   - Made `Promise` implement `Runnable` with CAS `started` flag and
     `Promise.schedule(Runnable)`; `Promise.get()` on a `PoolThread` helps run
     unstarted tasks in place without `queue.remove()`. Updated all four
     `submit` callers (`_emit_async_wrapper`, `__anext__`, `aclose`,
     `anext_default`), verified with `ripwire . --grep='submit(' --grep-in=any`.
   - Added `$anext_direct()` and `$aclose_direct()` to async generators in
     `Py2APK/compiler_j/generators.py` and wired `_async_for_statement` /
     `_emit_async_close_implicit` to use them on the caller's pool thread.
   - Added `Promise.detach()` for unawaited `Promise` expression statements in
     `Py2APK/compiler_j/loops.py`, and `py2apk$ErrorReaper` (`PhantomReference`
     + `ReferenceQueue`) for failed unawaited `Promise` objects kept in locals.
   - Added `is_pool_thread()` check to `check_run_thread()` so `asyncio.run` on
     a pool thread raises `RuntimeError("asyncio.run() cannot be called from a running event loop")`.

3. **Phase 3 — Documentation and verification**
   - Updated `docs/covered.md`, `docs/not-covered.md` (including the 3 open
     stall cases and fixing the broken `asynccontextmanager` sentence),
     `docs/asyncio-threads.md`, `ROADMAP.md`, and `Py2APK/stdlib/asyncio.py`.

## Baseline and Impact Checks

- `sila prime`: ran at `2026-12-25T03:57:12Z`.
- `sila recall`: `"Promise"` (5 matches), `"await"` (5 matches), `"executor"` (5 matches).
- `ripwire . --impact=_await_promise`: 9 reachable symbols in `async_await.py`.
- `ripwire . --impact=_emit_async_wrapper`: 1 reachable symbol (`_compile_async_method`).
- `PYTHONHASHSEED=0 just jasmin-snapshot` saved 474 `.j` files; `just jasmin-diff`
  showed 109 changed `.j` files, all async idioms or async templates (`$direct`,
  `Promise.schedule`, `<clinit>` warm-up, `$anext_direct`); `.py2apk/jasmin-baseline.json`
  removed.

## Measurements (OpenJDK 25.0.5.1, Linux x86_64, ceiling 16)

Android: not run (no booted Android emulator/device attached).

| Metric | Measured (OpenJDK 25.0.5.1, ceiling 16) |
|---|---|
| One `await` of a small function (100k iters) | `0.157 µs` |
| 1 chain of 4 calls (50 ms leaf) | `54.3 ms`, `4` threads |
| 5 chains of 4 calls (50 ms leaf) | `52.1 ms`, `6` threads |
| 10 chains of 4 calls (50 ms leaf) | `52.1 ms`, `11` threads |
| 100 chains of 4 calls (50 ms leaf) | `352.2 ms`, `16` threads |
| Caller time to start 1 task | `0.839 ms` |
| Caller time to start 100 tasks | `1.260 ms` |
| Enqueue cost at 0 vs 10000 waiting | `7.826 µs` (cold) vs `0.694 µs` (warm, O(1)) |

## UI Thread and Thread Pool Audit (`AGENTS.md`)

- **No ANR (UI thread never blocked)**: `asyncio.run`, unfinished `Promise.get()`,
  and unfinished `Future.get()` raise `RuntimeError` on the UI thread; all
  templates (`weather_builtin`, `weather_okhttp_gson`, `kitchensink`) call
  `async def` without waiting and update UI via `runOnUiThread`/`Handler`, and
  `blank`/`chart`/`helloworld` have no blocking async waits. Proven by
  `test_jvm_ui_thread_guard_with_fake_looper` and `test_templates_compile.py`.
- **Pre-allocated ready threads (not zero at start)**: `<clinit>` on any project
  class/module with `async def` warms 4 ready daemon threads asynchronously, and
  idle shrinkage stops at 4. Proven by `test_pool_shape_warmup_reaper_and_run_guard`.
- **Hard ceiling with queue**: Pool grows to 16 and queues extra tasks in an
  unbounded `LinkedTransferQueue`; peak threads never exceed ceiling. Proven by
  `test_pool_shape_warmup_reaper_and_run_guard` (`burst=16 queued=14`) and
  `test_deadlock_suite_and_deep_help_stack` (ceilings 1, 2, 16).
- **No deadlock from ceiling**: Direct same-thread `await`, direct `async for`
  / `aclose`, and `Promise.get()` waiter help prevent deadlock across chains,
  `gather`, generators, `Lock`/`Semaphore`/`BoundedSemaphore`, random trees, and
  3000-level help chains. Proven by `test_deadlock_suite_and_deep_help_stack`.

## Validation Results

- `just check`: PASS (`ty check --error-on-warning Py2APK tests`).
- `just lint`: PASS (`ruff check .`).
- `just test tests/test_async_await.py tests/test_async_generators.py tests/test_async_runtime.py tests/test_templates_compile.py tests/test_pythonic_types.py`: PASS (all 5 files green, including `tests/idioms/await_chain.py` matching CPython byte-for-byte).
- `ripwire . --doc-drift --legend=dict`: 0 drift on all edited docs (`docs/covered.md`, `docs/not-covered.md`, `docs/asyncio-threads.md`, `ROADMAP.md`).
- `ripwire . --quality-delta=af1e22e.. --format=lines`: 0 complexity gating rows; remaining rows are known mixin/Jasmin-entry `dead-code`, `short-horizon-churn`, and Jasmin-template `duplication` false positives.
- `sila facts verify`: exit code 0, 276/276 blocks verified (0 violation delta).
- `sila clean --repo --dry-run`: no goal-created artifacts (only standard `.ruff_cache` and `__pycache__`).

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "async-pool",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "Promise", "matches": 5},
    {"query": "await", "matches": 5},
    {"query": "executor", "matches": 5}
  ],
  "memos": [],
  "lessons": [
    {"id": "fact_1078078f"}
  ],
  "cases": [
    {"id": "fact_23ad8145"}
  ],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_8f8a8f768362"
  }
}
```
