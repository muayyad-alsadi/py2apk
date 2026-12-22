# Facts: Stop `_run_body` from resetting `try`-born locals in loops

## Measured

2026-12-22, discovered during the `generator-try-except` multi-model
critique:
- In an ordinary (non-generator) function, a local first assigned inside
  a `try` block inside a loop gets reset to its default (`0`/`null`) on
  every iteration.
- Example: a loop that assigns `x = 5` on `i == 0` inside `try` and
  prints `x` on each pass prints `x 5`, `x 0`, `x 0` on the JVM instead
  of `x 5` three times on CPython.

## Current State

- `_run_body` (`Py2APK/compiler_j/exceptions.py:106`) calls
  `self._define_born(mark, defined)` (`Py2APK/compiler_j/module.py:1756`)
  at the start of the `try` body.
- Because the `try` sits inside a loop, emitting default stores at
  `mark` runs on every iteration instead of once before the loop (or at
  method entry).

## Constraints

- Locals first assigned inside a `try` body must still be initialized
  before any exception handler edge so the JVM verifier (`-Xverify:all`)
  accepts the bytecode.
- Existing `tests/test_try_exits.py` and `tests/idioms/` output must
  stay identical (except for the fixed loop behavior).
- No new dependency.
