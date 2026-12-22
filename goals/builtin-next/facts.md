# Facts: Support `next(it)` and `next(it, default)` builtin

## Measured

2026-12-22, discovered during the `generator-try-except` multi-model
critique:
- Calling `next(it)` on a generator or iterator fails to compile today
  with `unsupported builtin next`.
- `for x in it:` works on generators (calling `hasNext()` and `next()`
  on the Java `Iterator`), while `next(it)` and `next(it, default)` do
  not compile.

## Current State

- Sync generators implement `java.util.Iterator` (`hasNext()` and
  `next()` throwing `java.util.NoSuchElementException`).
- `anext()` for async generators is planned in `async-suspend`; sync
  `next()` has no lowering in `Py2APK/compiler_j/builtins.py` yet.

## Constraints

- `next(it)` returns the next item or raises `StopIteration` when
  exhausted.
- `next(it, default)` returns `default` when `it.hasNext()` is `False`
  (without throwing).
- JVM output matches CPython on `tests/idioms/builtin_next.py`.
- No new dependency.
