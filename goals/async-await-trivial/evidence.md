# Evidence: Await promises with async def

Verdict: PASS

## Implementation Summary

- Phase 1: added `Py2APK/compiler_j/async_await.py` with `_AsyncMixin`
  for `async def` and `await` lowering and promise element metadata.
  Added `LocalType.promises`, compiler `promises`, `in_async`,
  `promise_elements`, and `Promise[T]`/`Promise[None]` annotation
  handling. Indexed async module functions and methods in `module.py`
  and `indexer.py`, including inline imports. Rejected async
  constructors, decorators, generators, nested async definitions, and
  missing annotations. Lambda bodies save and restore promise state and
  clear `in_async`.
- Phase 2: lowered each async definition to a public `Promise`-returning
  wrapper plus a synthetic `$async$N` `Runnable` task with captured
  quoted fields and a private `$body` method. The wrapper allocates
  `py2apk/Promise`, constructs the task, calls `py2apk/submit`, and
  returns the promise. `run()` catches `Throwable` and completes or
  fails the promise. `await` lowers to `Promise.get()` or
  `Future.get()` with boxed `checkcast` and unboxing. Expected-type
  hooks narrow `Future` results through annotated assignment, return,
  call arguments, and `typing.cast`. Promise metadata resolves same-file,
  cross-file, aliased, keyword, and parent-module calls. `resolved` and
  `rejected` are supported. Fixed `_restore_yield_type` to emit boxed
  `checkcast` before `xxxValue`.
- Phase 3: extended `tests/_compile_helpers.py` with Promise catalog rows
  and shared compile and JVM helpers. Added `tests/test_async_await.py`
  with compile tables, a rejection table, a JVM `-Xverify:all` round trip
  with concurrent timing, Future narrowing, generator and list unboxing
  regression coverage, cross-file calls, inline imports, and `await` in
  control flow. Updated the generator test to expect
  `java/util/NoSuchElementException`.
- Phase 4: updated `docs/covered.md`, `docs/not-covered.md`, and
  `ROADMAP.md`. Fixed the old `goals/api-level-fields/facts.md` anchor
  so doc drift is zero.

## Verification Results

- `just check`: exit 0, `ty check --error-on-warning Py2APK tests`
  passed.
- `just lint`: exit 0, `ruff check .` passed.
- `python3 -m unittest discover -s tests -p 'test_async_await.py' -v`:
  Ran 6 tests, OK.
- `python3 -m unittest discover -s tests -v`: Ran 207 tests, OK.
- `ripwire . --quality-delta --legend=compact`: exit 0, `gating="0"`.
  Four short-horizon churn and class aggregate rows are acknowledged
  with reason in `.ripwire_quality_acks`.
- `ripwire . --doc-drift --legend=compact`: exit 0, `drift="0"`,
  `clean="54"`.
- `sila facts verify`: exit 0, 50 / 50 blocks verified, zero integrity violations.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "async-await-trivial",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "async await Future", "matches": 1}
  ],
  "memos": [{"id": "fact_2c7cee04"}],
  "lessons": [{"id": "fact_418defdd"}],
  "cases": [{"id": "fact_586c9c87"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_cba26f4dc414"
  }
}
```
