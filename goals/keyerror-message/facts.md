# Facts: Support `KeyError(msg)` with a message argument

## Measured

2026-12-22, discovered during the `generator-try-except` multi-model
critique:
- `raise KeyError()` compiles, while `raise KeyError("b")` fails to
  compile today.
- `Py2APK/stdlib/requests.py:84` already contains `raise KeyError(key)`.

## Current State

- Exception constructors are mapped in `Py2APK/compiler_j/exceptions.py`
  and `Py2APK/compiler_j/builtins.py`.
- `KeyError` maps to a Java exception class whose 1-argument string
  constructor (or message formatting) is not wired for `KeyError(msg)`.

## Constraints

- `raise KeyError()` and `raise KeyError(msg)` (for `str` and other
  values) compile and run on the JVM.
- `except KeyError as e:` catches both forms and `str(e)` matches
  CPython (or documented exception message behavior in
  `tests/idioms/exceptions.py`).
- No new dependency.
