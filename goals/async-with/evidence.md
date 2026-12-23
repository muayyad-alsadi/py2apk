# Evidence: Compile async with, and add asyncio.Lock, Semaphore, and BoundedSemaphore

Verdict: PASS

## Implementation Summary

1. **Sync `with` repair, annotations, and `as` target inference**
   - `_emit_exit` in `Py2APK/compiler_j/exceptions.py` now validates all three
     exit parameters, passes three `None` values on normal exit, passes
     `e.getClass()` for `Object`/`Class` first parameters, and `e` for
     `Throwable`. It handles `-> None`, `-> bool`, `-> bool | None`, and
     `-> object` (`py2apk.truth` for reference results). Reverse hints point
     to `use async with` when a sync `with` sees async-only methods.
   - `type[BaseException] | None` and bare `type | None` map to
     `java/lang/Class` in both `_named_subscript_annotation` and
     `_named_subscript_type`; cross-module tests exercise both readers.
   - `infer.py` gives `with`/`async with` targets the `__enter__`/`__aenter__`
     return type when known, and stays unknown otherwise.
   - The prerequisite `try-loop-local-reset` behavior landed: protected-region
     born defaults are collected once and inserted at method entry in sync,
     async, and context bodies instead of every loop pass.

2. **`async with` pass-2 processor and writer intrinsics**
   - Added `async_with` in `Py2APK/compiler_j/passes/statements.py`, registered
     before `closures_nested` and `function_facts`. It rejects use outside an
     `async def`, lowers one or more items to `try`/`except BaseException`/
     `finally` with `await`, keeps target binding inside `try`, and uses
     `ctx.new_name` temporaries. No-`as` items avoid storing a void
     `__aenter__` result.
   - Added `_ExitTrue` and `_ExcArg` writer intrinsics; shared exit parameter
     validation and first-argument conversion live in `base.py` and `calls.py`.
     Missing/wrong async protocols give clear errors naming `__aenter__` or
     `__aexit__`, with `use with` when only sync methods exist.

3. **`asyncio` synchronization and async `nullcontext`**
   - Added fair `JavaSemaphore(n, True)` based `Semaphore`, `BoundedSemaphore`,
     and `Lock` (with `AtomicBoolean` double-release guard) to
     `Py2APK/stdlib/asyncio.py`, plus async `__aenter__`/`__aexit__` on
     `contextlib.nullcontext`.
   - Added Java Semaphore fair constructor, `availablePermits`, and
     `tryAcquire` to the stubs, runtime cache catalog, and test helper catalog.

4. **Tests, idiom, and documentation**
   - Added `tests/idioms/async_with.py` covering order, no `as`, attribute/
     subscript/tuple targets (including failed tuple unpack exit), many items,
     nesting, exit result kinds, errors, failed enter/exit, returns, loops,
     carried locals, user names, nonlocal closure, async generator yield,
     20-task `Lock` counter, `Semaphore(2)` gate, bounded/double-release
     errors, exit-path releases, and `async nullcontext`.
   - Updated async rejection tables, AST pass positive/negative/idempotence/
     order tests, sync exit protocol tests, and cross-module annotation test.
   - Updated `docs/covered.md`, `docs/not-covered.md`, `ROADMAP.md`,
     `docs/ast-passes.md`, `docs/asyncio-threads.md`, and linked the thread
     document from `Py2APK/stdlib/asyncio.py`.
   - Updated template `pyproject.toml` files and `docs/checking.md` for the
     renamed `ty` rule `unused-coroutine`.

## Baseline and Impact Checks

- `sila prime`: ran at session start; recalled `async with` (5 matches),
  `Promise` (5 matches), and `cleanup` (5 matches).
- `ripwire . --impact=_emit_exit`: checked callers in `exceptions.py`.
- `sila case`, `sila lesson`, and `sila memo` recorded grounded to changed files.
- `ripwire . --doc-drift --legend=compact`: `drift="0"` across all docs.
- `ripwire . --quality-delta --legend=compact`: `gating="0"` (verdict warn;
  only non-gating minor/new-symbol rows remain).

## Validation Results

- `just check`: PASS (`ty check --error-on-warning Py2APK tests`).
- `just lint`: PASS (`ruff check .`).
- Full test suite (`python3 -m unittest discover -s tests -v`): **400 tests, OK**
  in 471.84 s (472.42 s wall). This exceeds the 5-minute target and matches the
  pre-existing suite runtime; all tests are green.
- `tests/idioms/async_with.py`: JVM output matches CPython byte-for-byte.
- `sila facts verify`: exit code 0 (199/199 blocks verified at write time).
- Cleanup: `sila clean --repo --dry-run` reports the repository clean.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "async-with",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "async with", "matches": 5},
    {"query": "Promise", "matches": 5},
    {"query": "cleanup", "matches": 5}
  ],
  "memos": [
    {"id": "fact_f441a6ec"}
  ],
  "lessons": [
    {"id": "fact_a9df2272"}
  ],
  "cases": [
    {"id": "fact_283cd246"}
  ],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_5b8bcff7e543"
  }
}
```
