# Facts: Support `next()`, `iter()`, and PEP 479 generator exhaustion

## Measured

2026-12-24, commit `9f25f86` (50+ JVM vs CPython probes during multi-model
critique):
- `next(g)` and `next(g, -1)` fail with `unsupported builtin next`.
- `iter([1, 2])` fails with `unsupported builtin iter`.
- Generator `hasNext()` only checks `$state != -1` and stays `True` on an
  empty generator (`gen(0).hasNext()` is `True`) and after the final `yield`,
  so `hasNext()` cannot be used for `next(it, default)`.
- `_note_iterator` (`Py2APK/compiler_j/loops.py:329`) keeps one shared
  element type for all `Iterator[T]` values; two iterators of different types
  (`Iterator[int]` and `Iterator[str]`) crash with `IncompatibleClassChangeError`.
- A `StopIteration` leaking out of a generator body (`yield next(empty)`)
  ends the outer loop silently instead of raising `RuntimeError` (PEP 479).
- `anext(g, None)` fails because `None` default has no boxed `T | None` rule.
- `self.x = next(g)` fails because Pass 1 (`infer.py`) does not know `next`
  or `iter`; `lambda it: next(it)` fails because `_BUILTIN_CALLS`
  (`lambdas.py`) omits `"next"` and `"iter"`.

## Current State

- `anext()` is already shipped (`Py2APK/compiler_j/async_await.py:425`
  `_emit_anext_default`) and serves as the typing/error exemplar.
- `StopIteration` already maps to `java/util/NoSuchElementException`;
  `KeyError` is already separate (`py2apk/KeyError`).
- `py2apk.next_or` (`Py2APK/stdlib/py2apk.py:200`, runtime body in
  `Py2APK/compiler_j/runtime.py`) calls `Iterator.next()` and catches
  `NoSuchElementException`, returning the default. Verify whether
  `GeneratorClosed` after `g.close()` escapes `next_or` and ensure
  `next(g, d)` returns `d` on a closed generator.
- `for x in gen():` calls `next()` and catches `NoSuchElementException` (it
  does not call `hasNext()`); `it.next()` / `it.hasNext()` method forms also
  compile and must keep working.
- `_call_builtin_or_name` is at `Py2APK/compiler_j/infer.py:475`.
- `_compile_generator_body` is at `Py2APK/compiler_j/generators.py:1025`.

## Constraints

- Lower 1-arg `next(it)` to `Iterator.next()` (letting `NoSuchElementException`
  propagate as `StopIteration`) and restore `T` via `_restore_yield_type`.
- Lower 2-arg `next(it, default)` via `py2apk.next_or`: evaluate `it` then
  `default` eagerly in source order before advancing `it` (so side effects in
  `default` run even when not exhausted).
- Unify `T` and `default` cleanly: `T` + `None` yields boxed `T | None`
  (never unboxing `null`); numeric widening (`int` + `float`) widens safely;
  incompatible types fail at compile time with a clear error. Reuse this
  helper in `_emit_anext_default` (`Py2APK/compiler_j/async_await.py:425`).
- Read `java/util/Iterator` element type from `_items_of(descriptor)` and use
  `generator_elements` only for generated classes (fixes multi-iterator crash).
- Enforce PEP 479 in `_compile_generator_body`: catch `NoSuchElementException`
  from user body (excluding `_emit_generator_stop`), set `$state = -1`, and
  throw `RuntimeError("generator raised StopIteration")`.
- Implement `iter(x)` (`list`, `set`, `dict`, `str`, `tuple`, `range`,
  `Iterator`, `Iterable`, `__iter__`) and `iter(callable, sentinel)` as a
  pass in `Py2APK/compiler_j/passes/` (hoisting to generators per
  `docs/ast-passes.md`), plus Pass 1 inference in `infer.py` and
  `_BUILTIN_CALLS` in `lambdas.py`.
- Preserve shadowing when a local, parameter, or function is named `next` or
  `iter`.
- Reject invalid arity (0 or >2), keywords, starred args, non-iterators
  (`next([1, 2])`: suggest `iter()`), async generators (suggest `anext()`),
  and stored `map`/`zip` lists with clear source-line errors.
- Run `touch Py2APK/stdlib` if `Py2APK/stdlib/` is edited.
- JVM output matches CPython on `tests/idioms/builtin_next.py`. No new
  dependency.

## Known Limits (Document in `docs/not-covered.md`)

- Custom user classes defining `__next__` returning `self` as `Iterator[T]`
  (requires sync `.implements java/util/Iterator` + bridge synthesis).
- `iter(xs)` followed by `xs.append(2)` misses the appended item when
  hoisted over a snapshot (linked to `list-param-alias` #42).
- Stored `map(...)` / `zip(...)` values are eager lists today (separate
  iterator-class prerequisite).

## Git Pin Points
- goal created: `903184c`
- goal first verification passed: `b12cdbb`
- goal last verification passed: `b12cdbb`
