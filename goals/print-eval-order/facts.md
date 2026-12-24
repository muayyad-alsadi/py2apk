# Facts: Match CPython `print()` evaluation order and keywords

## Measured

2026-12-24, commit `9f25f86` (47 JVM vs CPython probes during multi-model
critique; 32 differed):
- `print(1, f(2))` prints `1 ` before calling `f(2)` (CPython prints `f 2`,
  then `1 2`).
- `sep=` runs 0 times on `print(sep=s())` and `print(1, sep=s())`, and N-1
  times on 3+ args (CPython evaluates `sep=` once).
- `print(1, 2, end=e(), sep=s())` evaluates `sep` before `end` instead of
  source order (`e()`, then `s()`).
- `lower_spread_print` (`sep.join([str(...)])`) evaluates `sep` first and
  calls `str()` eagerly, breaking mutable aliasing and `__str__` timing:
  - `print(xs, xs.pop())` -> JVM `[1, 2, 3] 3`, CPython `[1, 2] 3`
  - `print(b, b.bump())` -> JVM `Box1 2`, CPython `Box2 2`
  - `print(1, *items(), Bad())` -> JVM raises with no output; CPython prints
    `1 7 8` before `Bad.__str__` raises.
- `sep=None`, `end=None`, `flush=True`, and `file=None` are compile errors;
  `sep` typed `str | None` prints `1None2` instead of `1 2`.
- `is_spread_print` rewrites starred calls even when a user function shadows
  `print`.

## Current State

- `ast-passes` has landed.
- Plain `print()` is emitted by:
  - `_emit_print_call` (`Py2APK/compiler_j/calls.py:963`)
  - `_print_value` (`Py2APK/compiler_j/calls.py:946`)
  - `_print_words` (`Py2APK/compiler_j/calls.py:923`)
- Starred `print(*items)` is rewritten by `is_spread_print`
  (`Py2APK/compiler_j/passes/statements.py:155`) and `lower_spread_print`
  (`Py2APK/compiler_j/passes/statements.py:168`).
- `_hold_value` (`Py2APK/compiler_j/comprehensions.py:308`) already holds raw
  expression values in temporaries without converting to text.
- `tests/test_pythonic_types.py` automatically runs `tests/idioms/*.py` on
  JVM vs CPython (note: `just test` with no args skips it, so pass it
  explicitly).

## Constraints

- **Two-step CPython rule:**
  1. Evaluate all positional/starred arguments left to right, then all
     keywords (`sep`, `end`, `flush`, `file`) once in `node.keywords` source
     order, holding **raw values** (do NOT convert to `str` in step 1).
  2. Only after all evaluations succeed, convert each value to text and write
     to `System.out` (defaulting `null` `sep`/`end` to `" "`/`"\n"`, and
     calling `PrintStream/flush()V` when `flush` is truthy).
- **Exact fast-path rule:** Emit no temporaries when every argument and
  keyword is an `ast.Constant` or plain local `Name` with no later expression
  that can have side effects (including `:=` or global/closure rebinding),
  and keep single-argument `print(expr)` with constant/absent keywords
  unchanged.
- Respect user-defined `def print(...)` shadowing in `is_spread_print`.
- Preserve working regressions: side-effecting `__str__`, `print(x, (x := 2))`,
  and stars over strings, dicts, tuples, generators, and empty lists.
- No new dependency.

## Known Limits (Document in `docs/not-covered.md`)

- `file=<stream>` (non-`None`, e.g. `sys.stdout`/`sys.stderr`): requires the
  `sys` module and a writable stream/`TextIO` protocol (pre-documented
  prerequisite). `file=None` is supported in this goal.

## Git Pin Points
- goal created: `903184c`
- goal first verification passed: `b12cdbb`
- goal last verification passed: `b12cdbb`
