# Evidence: `async-suspend`

Verdict: PASS

## Implementation Summary

- **Phase 1 (`550015f`)**: Enabled `yield` inside `finally` for synchronous and async generators using post-body `lookupswitch` dispatch; verified zero `VerifyError` on JVM and Android API 35 (`emulator-5554`).
- **Phase 2 (`5f5613a`)**: Implemented `Promise.then`, `$enter` inline fast path + normal `def` override bridge, `await_suspend` Pass 2 processor (`Py2APK/compiler_j/passes/await_suspend.py`, documented in `docs/ast-passes.md`), `_Suspend` lowering for `$enter`, `Promise`, `__await__`, `gather`, and blocking Java `Future`, non-blocking `asyncio.sleep` (shared timer thread), fair non-blocking `Lock`/`Semaphore`/`BoundedSemaphore`, blocking-mode loop in `Promise.get()`, non-blocking `contextlib.aclosing`, and compile-time rejection of `await` inside `with java.util.concurrent.locks.Lock`.
- **Phase 3 (`7b06750`)**: Implemented `Event`, `Condition`, `Queue` (`QueueEmpty`, `QueueFull`, cancellation-safe), `asyncio.Task[T]` (`cancel`, `cancelled`, `done`, `result`, `exception`, `add_done_callback`), `CancelledError`, `InvalidStateError`, `shield`, `wait_for`, `async with timeout(delay)` (via `PoolThread.current_task` + `caller_task()`), `TaskGroup` + builtin `ExceptionGroup`, `to_thread(f, *args)`, dedicated 4-to-64 I/O pool (`py2apk$IoExecutorHolder`, `submit_io`, `asyncio-io-*` daemon threads), I/O-pool streams (`readexactly`, `readuntil`, `IncompleteReadError`, socket close on cancel), and `aiohttp._exchange` on the I/O pool with cancel-disconnect and `ClientTimeout.total` stopping blocked reads.
- **Phase 4 (`Decided: no`)**: Benchmarked a 100M-turn loop (`s += i`) on OpenJDK 25 and Android API 35 ART:
  - OpenJDK 25: baseline `78.41 ms`, `nanoTime` every turn `4363.31 ms (+5464.9%)`, stride 4096 + `nanoTime` `79.77 ms (+1.7%)`, `volatile` every turn `78.47 ms (+0.1%)`, stride 4096 + `volatile` `78.59 ms (+0.2%)`.
  - Android API 35 (ART): baseline `127.86 ms`, stride 4096 + `nanoTime` `152.99 ms (+19.7%)`, `volatile` every turn `281.40 ms (+120.1%)`, stride 4096 + `volatile` `151.20 ms (+18.3%)`.
  - Fastest option on ART is +18.3% (> 5% gate), so loop preemption is `Decided: no` and documented in `docs/asyncio-threads.md` with `await asyncio.sleep(0)` as manual yield.
- **Phase 5**: Fixed `_await_each` to emit a suspending `ast.For` outside `_inner_scope()`, added `tests/idioms/await_suspend.py` and `tests/idioms/asyncio_tasks.py`, added ceiling 1/2/16 stress tests (100 `Event` waiters, 20 `Semaphore(0)` waiters, `Lock` release, 100 infinite sleepers + short task, 10,000 waiting tasks, sync `Promise.get()`, 40 fixed-seed race/cancel rounds), and updated `docs/asyncio-threads.md`, `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`.

## Benchmarks (Phase 5)

| Metric | OpenJDK 25 | Android API 35 (`emulator-5554`) |
|---|---|---|
| One `await` of a small `async def` | `0.802 µs` | `0.751 µs` |
| Chain of four `async def` calls | `1.714 µs` | `2.642 µs` |
| 10,000 waiting tasks (`sleep`) | `10000 done, 18 threads, +13.42 MB` | `10000 done, 18 threads, +12.56 MB` |

Note: `Android6-Pixel-API-23` was skipped per user instruction (headless SIGSEGV `-11` on this host).

## Verification

- `just check` (`ty check --error-on-warning Py2APK tests`): PASS
- `just lint` (`ruff check .`): PASS
- `just test tests/test_pythonic_types.py tests/test_templates_compile.py tests/test_ast_passes.py tests/test_async_runtime.py tests/test_async_await.py tests/test_async_generators.py tests/test_aiohttp.py`: PASS (all 7 files, including all 103 CPython-vs-JVM idioms and the 100-request 60-barrier `aiohttp` test)
- `ripwire . --doc-drift --legend=compact`: 0 drift on all touched docs (`docs/ast-passes.md`, `docs/asyncio-threads.md`, `docs/covered.md`, `docs/not-covered.md`, `ROADMAP.md`)
- `sila facts verify`: exit code 0, 286/286 blocks verified (0 violation delta)
- `sila clean --repo --dry-run`: no goal-created artifacts (only `.ruff_cache` and `__pycache__`)

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "async-suspend",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "await", "matches": 5},
    {"query": "generator", "matches": 5},
    {"query": "state machine", "matches": 5}
  ],
  "memos": [],
  "lessons": [
    {"id": "fact_d54a7d9f"}
  ],
  "cases": [
    {"id": "fact_536b7796"}
  ],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_58697294eec1"
  }
}
```
