# Evidence: Add Promise and shared executor runtime

Verdict: PASS

## Implementation Summary

- Phase 1: added `Promise` and module helpers `resolved`, `rejected`,
  `executor`, and `submit` to `Py2APK/stdlib/py2apk.py` with
  `Semaphore(0)` and `AtomicBoolean(False)`. `is_done` reads
  `settled.get()`. Added the API-1 concurrent catalog rows, interface
  relation rows, and `ty-stubs` package files. Added the
  `py2apk.executor()` intrinsic in `Py2APK/compiler_j/module.py` that
  emits `py2apk$DaemonFactory`, `py2apk$ExecutorHolder`, and the
  `py2apk/AsyncIterator` and `py2apk/AsyncIterable` interfaces. Boxed
  primitive call arguments for `java.lang.Object` parameters in
  `base.py` and `calls.py`, and updated `_needs_runtime` for async AST
  nodes. Also registered same-source classes in the compiler project map
  so standalone module compilation resolves their constructors.
- Phase 2: extended `tests/_compile_helpers.py` with shared Promise
  catalog rows and `_compiled_with_stdlib(..., promise=True)`. Added
  `tests/test_async_runtime.py` covering the stdlib cache list and
  Jasmin output, runtime catalog descriptors, primitive boxing,
  `_needs_runtime`, and a JVM round trip with `java -Xverify:all`. The
  JVM test covers `None`, boxed primitives, references, concurrent
  `get()` waiters, double-settlement idempotency, `fail()` propagation,
  `resolved`/`rejected`, `is_done`, executor reuse, nested task waits,
  and prompt JVM exit. All Jasmin assembly runs assert empty stderr.
- Phase 3: updated `docs/covered.md`, `docs/not-covered.md`, and
  `ROADMAP.md`. Fixed the pre-existing Ruff lint findings in untouched
  stdlib/template/test files so `just lint` is green.

## Verification Results

- `touch Py2APK/stdlib`: exit 0.
- `just check`: `ty check --error-on-warning Py2APK tests` — All checks passed!
- `just lint`: `ruff check .` — All checks passed!
- `python3 -m unittest discover -s tests -p 'test_async_runtime.py' -v`:
  Ran 5 tests in 3.159s — OK.
- `python3 -m unittest discover -s tests -v`:
  Ran 201 tests in 25.746s — OK.
- `ripwire . --quality-delta --legend=compact`: `gating="0"`, exit 0
  (`verdict v="warn"`, no gating rows).
- `ripwire . --doc-drift --legend=compact`: zero drift in touched docs;
  only the pre-existing `goals/api-level-fields/facts.md:95`
  `class_api_since` anchor remains.
- `sila facts verify`: exit 1 due to 3 pre-existing ledger hash-link
  violations in the shared knowledge store; the 3 reported violations
  existed before this goal's changes.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "promise-runtime",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "Promise async executor", "matches": 0}
  ],
  "memos": [{"id": "fact_65430612"}],
  "lessons": [],
  "cases": [{"id": "fact_ee43d866"}],
  "facts_verify": {
    "exit_code": 1
  },
  "handoff": {
    "id": "hoff_19086cddc39c"
  }
}
```
