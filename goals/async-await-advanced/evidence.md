# Evidence: Lower async generators and async for

Verdict: PASS

## Implementation Summary

- Phase 1: added async generator metadata and lowering. `async def`
  functions and methods with `yield` compile to a synthetic
  `Class$agen$N` object. The synthetic class implements
  `py2apk/AsyncIterator`, `py2apk/AsyncIterable`, and
  `java/lang/Runnable`, exposes `__aiter__`, `__anext__`, and a private
  `$step` state machine, and uses an `AtomicBoolean` guard. Concurrent
  `__anext__` calls fail their promise with `IllegalStateException`;
  the guard clears before promise settlement. `Class$agen$N` uses
  `java/util/NoSuchElementException` on exhaustion and boxes or casts
  yielded values. Added `LocalType.async_generators`,
  `collections.abc.AsyncIterator`/`AsyncIterable` imports and annotation
  descriptors, and rejection checks for raw/malformed annotations,
  `-> None` with yield, wrong yield types, `yield from`, return values,
  `async def __init__`, decorators, and nested async definitions.
- Phase 2: registered `ast.AsyncFor`, resolved synthetic async
  generators, `AsyncIterator[T]`/`AsyncIterable[T]` parameters and
  locals, and user classes with `__aiter__`/`async __anext__`. Added
  implicit async interfaces and concrete-return `__aiter__` bridges,
  interface compatibility in `_related`, and async iterator metadata in
  the indexer. Added `anext()` and `anext(it, default)` lowering with
  element metadata propagation for `p = anext(gen)` and
  `await anext(gen)`. Added separate iterable/iterator support and
  direct `__anext__` calls. Added shared caught-iterator loop lowering for
  `break`, `continue`, `else`, tuple targets, and
  `java/util/NoSuchElementException`. Fixed the remaining synchronous
  generator `for` catch from `java/lang` to `java/util`.
- Phase 3: extended `tests/_compile_helpers.py` with
  `NoSuchElementException`, `IllegalStateException`, and
  `AtomicBoolean.set` catalog rows and shared assertion/JVM helpers.
  Added `tests/test_async_generators.py` with compile tables, rejection
  tables, structured bytecode assertions, sync-generator regression
  coverage, and a `java -Xverify:all` JVM round trip covering sequence
  consumption, exhaustion, `else`, `break`, `continue`, tuple targets,
  await inside generators, `await anext`, user async iterators through
  interface annotations, concurrent rejection with continued use, and
  captured `self` updates. Updated `tests/test_async_await.py` for the
  new async-generator behavior and updated loop/stdlib expectations.
- Phase 4: documented async generators, `async for`, `anext()`,
  `AsyncIterator`/`AsyncIterable`, concurrent rejection, user iterator
  bridges, and the sync-generator exception fix in `docs/covered.md`,
  `docs/not-covered.md`, and `ROADMAP.md`. Quality delta gating is zero
  and doc drift is zero.

## Verification Results

- `just check`: exit 0, `ty check --error-on-warning Py2APK tests`
  passed.
- `just lint`: exit 0, `ruff check .` passed.
- `python3 -m unittest discover -s tests -p 'test_async_generators.py' -v`:
  7 tests, OK.
- `python3 -m unittest discover -s tests -p 'test_cli_compile_generator.py' -v`:
  3 tests, OK.
- `python3 -m unittest discover -s tests -p 'test_cli_compile_stdlib.py' -v`:
  29 tests, OK.
- `python3 -m unittest discover -s tests -v`: 214 tests, OK.
- `ripwire . --quality-delta --legend=compact`: exit 0,
  `gating="0"`.
- `ripwire . --doc-drift --legend=compact`: exit 0, `drift="0"`,
  `clean="85"`.
- `sila facts verify`: exit 0, 53 / 53 blocks verified, integrity
  intact.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "async-await-advanced",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "async generators async for anext", "matches": 5},
    {"query": "async generator __anext__", "matches": 5}
  ],
  "memos": [{"id": "fact_66a821f4"}],
  "lessons": [{"id": "fact_a6f805e3"}],
  "cases": [{"id": "fact_73c4ad90"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_04f4a9722356"
  }
}
```
