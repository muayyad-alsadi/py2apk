# Facts: Support lambda *args/**kwargs, keyword calls, and multi-arity Callable values

## Current State (Verified)

- `docs/not-covered.md:89,121` documents `Callable[..., R]`, `lambda`
  with `*args`/`**kwargs`, and keyword calls of function values as
  unsupported (`tests/test_function_defaults.py:300`).
- Generated `py2apk$fn$` interfaces in `Py2APK/compiler_j/lambdas.py`
  have a single fixed-arity `apply(...)` method with no parameter-name
  metadata or varargs/kwargs dispatch.

## Design & Constraints

- Hard prerequisite (why split from `pass2-syntax-chores`): requires a
  call-ABI redesign for first-class function values (`py2apk$fn$`
  overloads or varargs/kwargs dispatch conventions) without regressing
  zero-overhead fixed-arity lambdas.

## Git Pin Points
- goal first verification passed: `2ee89a1`
- goal last verification passed: `2ee89a1`
