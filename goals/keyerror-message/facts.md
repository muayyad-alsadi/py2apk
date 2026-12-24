# Facts: Make `KeyError`, `LookupError`, and exception messages match CPython

## Measured

2026-12-24, commit `9f25f86` (90 JVM vs CPython probes during multi-model
critique):
- `generator-close` (`8a2b216`) added `KeyError` (`Py2APK/stdlib/py2apk.py:79`)
  extending `RuntimeException` with `def __init__(self, message: str = "")`.
- Current mismatches against CPython:
  - `str(KeyError("m"))`, `print(e)`, `f"{e}"`: JVM prints `m`, CPython `'m'`.
  - `KeyError("")`: JVM prints empty, CPython `''`.
  - `KeyError(None)`: JVM prints empty, CPython `None`.
  - `KeyError(3)`, `1.5`, `True`, `[1, 2]`, `KeyError("a", 2)`: compile error.
  - `except RuntimeError` before `except KeyError`: JVM hits `RuntimeError`.
  - `except LookupError` / `suppress(LookupError)`: `LookupError` unknown.
  - `e.args[0]`: unknown field; `repr(e)`: `py2apk.KeyError: m` vs `KeyError('m')`.
  - `class SubKeyError(KeyError): pass`: `_add_constructor` hardcodes
    `message: str = ''`, which breaks 0-arg `SubKeyError()` (double-quoting
    `''`) and rejects `SubKeyError(42)`.
  - `StopIteration("done")`: `NoSuchElementException` only exposes `<init>()V`.
  - `ValueError(3)` and `ValueError(other_exc)`: compile error / raw Java name.
- Already matching CPython today (must NOT double-quote): `d["b"]`,
  `d.pop("b")`, `del d["b"]`, and `s.remove("b")`, because
  `set_remove` (`Py2APK/stdlib/py2apk.py:320`) and
  `dict_item` (`Py2APK/stdlib/py2apk.py:379`) currently pass `represent(...)`.

## Current State

- `KeyError` is defined at `Py2APK/stdlib/py2apk.py:79` and mapped in
  `BUILTIN_CLASSES` (`Py2APK/compiler_j/types.py`).
- `set_remove` (`Py2APK/stdlib/py2apk.py:320`) and `dict_item`
  (`Py2APK/stdlib/py2apk.py:379`) pre-format keys with `represent(...)`.
- `_add_constructor` (`Py2APK/compiler_j/infer.py:1007`) synthesizes
  `message: str = ''` for `_ERRORS` subclasses.
- `_except_types` (`Py2APK/compiler_j/exceptions.py:175`) and
  `_suppress_catches` (`Py2APK/compiler_j/exceptions.py:330`) expand caught
  exception types.
- `Py2APK/stdlib/requests.py:84` raises `KeyError(key)` with a raw key.

## Constraints

- Define `class LookupError(Exception)` and `class KeyError(LookupError)` in
  `Py2APK/stdlib/py2apk.py` (extending `Exception`, NOT `RuntimeException`,
  so `except RuntimeError` does not catch `KeyError`), storing `self.args`
  and formatting 0 args -> `""`, 1 arg -> `represent(args[0])`, 2+ args ->
  tuple of `represent(...)` items. Add `__repr__` returning `KeyError(...)`.
- In the same edit, update `set_remove` (`Py2APK/stdlib/py2apk.py:320`) and
  `dict_item` (`Py2APK/stdlib/py2apk.py:379`) to pass raw `value` / `key` so
  each path applies `represent` exactly once (no double quotes).
- Run `touch Py2APK/stdlib` after editing `Py2APK/stdlib/py2apk.py`.
- Update `_add_constructor` (`Py2APK/compiler_j/infer.py:1007`) so `KeyError`
  subclasses forward 0/1/multi-arg values cleanly without injecting `''`.
- Map `LookupError` in `BUILTIN_CLASSES` and `_ERRORS`; make `except LookupError`,
  `suppress(LookupError)`, and `isinstance(e, LookupError)` also match
  `IndexOutOfBoundsException` (`IndexError`).
- Add `NoSuchElementException(String)` (`<init>(Ljava/lang/String;)V`) to
  `Py2APK/stdlib_cache.py` and `tests/_compile_helpers.py` for
  `StopIteration("msg")`.
- For one non-`str` argument on other mapped exceptions (`ValueError(3)`,
  `ValueError(other_exc)`), lower via `str(x)`, and return Python-named
  `repr(e)` for mapped exceptions.
- `GeneratorExit` keeps unquoted message text.
- JVM output matches CPython on `tests/idioms/exceptions.py` and
  `Py2APK/stdlib/requests.py:84`. No new dependency.

## Known Limits (Document in `docs/not-covered.md`)

- Tuple keys in `KeyError((1, 2))` print as `[1, 2]` (runtime array).
- `e.args` on Java-backed exception classes (`IllegalArgumentException`, etc.,
  requires a full custom exception hierarchy).
- `except RuntimeError` still catches Java `RuntimeException` subclasses
  (`ValueError`, `IndexError`, `TypeError`).

## Git Pin Points
- goal created: `903184c`
- `py2apk.KeyError` added by `generator-close`: `8a2b216`
- goal plan refined: `9f25f86`
