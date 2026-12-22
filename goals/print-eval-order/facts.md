# Facts: Evaluate all `print()` arguments before printing

## Measured

2026-12-22, during the `ast-passes` multi-model critique:
- `print(1, f(2))` (where `f(2)` prints `f 2` and returns `2`) currently
  outputs `1 f 2` followed by `2` on the JVM.
- CPython evaluates all arguments left to right before printing, so it
  outputs `f 2`, then `1 2`.

## Current State

- The `print()` emitter in `Py2APK/compiler_j/places.py` writes earlier
  arguments to `System.out` before evaluating later arguments.

## Constraints

- `print(1, f(2))` and multi-argument `print()` calls with side effects,
  `sep=`, and `end=` produce the exact same stdout as CPython.
- Keep simple single-argument or constant-only `print()` calls clean
  without unnecessary temporaries where safe.
- No new dependency.
