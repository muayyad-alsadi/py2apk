# Facts: Separate KeyError from StopIteration in generator loops

## Measured

2026-12-24, discovered during the `generator-close` multi-model critique:
- Both `KeyError` and `StopIteration` map to `java.util.NoSuchElementException`.
- When a generator raises `KeyError` (for example from a missing dict key
  `d["missing"]` or `raise KeyError()`), a `for` loop consuming the generator
  catches `NoSuchElementException` as end-of-iteration and stops silently
  instead of propagating `KeyError`.

## Constraints

- `KeyError` raised inside a generator must propagate out of a `for` loop
  (and `next()` / `list(gen())`) just like CPython.
- Normal generator exhaustion (`StopIteration`) must still end `for` loops
  cleanly without breaking `java.util.Iterator` compatibility.
- No new dependency.

## Git Pin Points
- goal created: `870133d`
