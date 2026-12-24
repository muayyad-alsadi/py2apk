# Plan: Make `KeyError`, `LookupError`, and exception messages match CPython

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock (`sila goals claim keyerror-message`), run
      `sila prime` and record the time. Run `sila recall` for `KeyError`,
      `LookupError`, and `represent`. Run `ripwire . --impact=` with
      `--format=lines --limit=20` on `KeyError`, `dict_item`, `set_remove`,
      `_add_constructor`, `_except_types`, and `_suppress_catches`.
- [ ] Add CPython-parity cases in `tests/idioms/exceptions.py` covering:
      - `str(e)`, `print(e)`, `f"{e}"`, and `repr(e)` for `KeyError()`,
        `KeyError("")`, `KeyError("missing")`, `KeyError(None)`,
        `KeyError(42)`, `KeyError(1.5)`, `KeyError(True)`,
        `KeyError([1, 2])`, `KeyError("a", 2)`, and `e.args[0]`
      - double-quote guards: `{"a": 1}["b"]`, `{"a": 1}.pop("b")`,
        `del d["b"]`, `{"a"}.remove("b")`
      - `except RuntimeError` before `except KeyError` (must hit `KeyError`)
      - `except LookupError`, `contextlib.suppress(LookupError)`, and
        `isinstance(e, LookupError)` catching both `KeyError` and `IndexError`
      - `class SubKeyError(KeyError): pass` with 0, `str`, and `int` args,
        `raise ... from`, `KeyError` inside a generator, and
        `except (KeyError, ValueError)`
      - `StopIteration("done")`, `ValueError(3)`, and `ValueError(other_exc)`.
- [ ] Add a runtime test in `tests/test_requests.py` verifying a missing
      header `"X"` in `CaseInsensitiveDict` prints `"'X'"`. Add rejection
      tests in `tests/test_cli_compile_try.py` for invalid keyword arguments.
      Confirm tests fail today with `just test tests/test_pythonic_types.py tests/test_cli_compile_try.py tests/test_requests.py`.

## Phase 2 — Implement `LookupError`, `KeyError`, and exception parity

- [ ] In `Py2APK/stdlib/py2apk.py`: add `class LookupError(Exception)` and
      update `class KeyError(LookupError)` (`*args: object`, `self.args`,
      0/1/multi-arg message helper, `__repr__`). In the same edit, update
      `set_remove` (`Py2APK/stdlib/py2apk.py:320`) and `dict_item`
      (`Py2APK/stdlib/py2apk.py:379`) to pass raw `value` / `key`. Run
      `touch Py2APK/stdlib`.
- [ ] Map `LookupError` in `BUILTIN_CLASSES` (`Py2APK/compiler_j/types.py`)
      and `_ERRORS` (`Py2APK/compiler_j/infer.py`). Update `_add_constructor`
      (`Py2APK/compiler_j/infer.py:1007`) so `KeyError` subclasses forward
      0/1/multi-arg values without injecting `''`.
- [ ] Update `_except_types` (`Py2APK/compiler_j/exceptions.py:175`),
      `_suppress_catches` (`Py2APK/compiler_j/exceptions.py:330`), and
      `isinstance` handling so `LookupError` also matches
      `IndexOutOfBoundsException` (`IndexError`).
- [ ] Add `NoSuchElementException(String)` (`<init>(Ljava/lang/String;)V`) to
      `Py2APK/stdlib_cache.py` and `tests/_compile_helpers.py` for
      `StopIteration("msg")`.
- [ ] Lower 1-arg non-`str` mapped exception calls (`ValueError(3)`,
      `ValueError(exc)`) via `str(x)` in `Py2APK/compiler_j/calls.py`, and
      return Python-named `repr(e)` for mapped exceptions.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` (`try, raise, and with`) and
      `docs/not-covered.md` (tuple key, Java-backed `e.args`,
      `RuntimeException` hierarchy limits); run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`, `just test tests/test_pythonic_types.py tests/test_try_exits.py tests/test_cli_compile_try.py tests/test_cli_compile_stdlib.py tests/test_cli_compile_generator.py tests/test_async_generators.py tests/test_requests.py`,
      and `ripwire . --quality-delta --format=lines`. Do not run
      `just full-test`.
- [ ] Run cleanup (`sila clean --repo --dry-run` clean, no leftover temp
      files).
- [ ] Record a `sila lesson` or `case`, run `sila facts verify`, write
      `goals/keyerror-message/evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`), before/after table, and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under `fix:`
      with `(goals/keyerror-message/goal.md)`, certify via
      `sila goals certify`, reconcile `sila goals`, and verify
      `sila goals --json` reports `implemented`, `verified`, and
      `unverified_count: 0`.
