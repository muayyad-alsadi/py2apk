# Plan: Support non-finite floats, Python float text, and math predicates

Read [facts.md](facts.md) first. Do not run in parallel with
`print-eval-order` (#33).

## Phase 1 — Baseline and tests first

- [x] Run `sila prime` and record the time. Run `sila recall` for `inf`,
      `nan`, `Double`, and `isinf`. Run `ripwire . --impact=` with
      `--format=lines --limit=20` on `_constant`, `_expression_as`,
      `_operand`, `_wide_literal`, `_bind_math_from_import`,
      `_emit_parse_builtin`, and `to_double`.
- [x] Run `just jasmin-snapshot` before any compiler edit.
- [x] Add `tests/idioms/math_special_floats.py` covering:
      - `math.inf`, `-math.inf`, `math.nan`, `-math.nan`, `1e400`, `1e999`,
        `from math import inf, nan, isinf, isnan, isfinite` (plus `as` alias),
        `import math as m`, parameter shadowing `math`, `float` and `double`
        places/module constants, function and dataclass defaults
      - `print(x)`, `str(x)`, `repr(x)`, `f"{x}"`, `f"{x!r}"`, `f"{x:.2f}"`,
        `"%s" % x`, `[x]`, `bool(x)` (including `1e20` and `1e-5`)
      - `float(...)`, `double(...)`, and `float(obj)` on `"inf"`, `"-inf"`,
        `"+inf"`, `"INF"`, `"infinity"`, `"-Infinity"`, `"  nan  "`, `"-nan"`,
        `"+NaN"`, `"1_000.5"`, and rejected `"1.5f"`, `"1.5d"`, `"0x1p3"`,
        `"infx"`, `""`
      - `math.isinf`, `math.isnan`, `math.isfinite` on `int`, `float`,
        `double`, `inf`, `-inf`, `nan`, `0.0`
      - comparisons (`==`, `!=`, `<`, `<=`, `>`, `>=`), `int(nan)` ->
        `ValueError`, `int(inf)` -> `OverflowError`, and float `%` / `//` on
        non-finite operands.
- [x] Update `test_math_from_import_rejects_unknown_and_specials` in
      `tests/test_ast_passes.py` so `inf`/`nan` succeed and unknown names
      stay rejected. Add table-driven Jasmin tests in
      `tests/test_cli_compile_fstring.py` checking `getstatic` instructions
      and rejection cases. Confirm tests fail on current JVM.

## Phase 2 — Constants, predicates, and runtime helpers

- [x] Add one shared helper in `Py2APK/compiler_j/base.py` emitting
      `Float/... F` or `Double/... D` for non-finite values; wire it into
      `_constant` (`Py2APK/compiler_j/base.py:440`), `_expression_as`
      (`Py2APK/compiler_j/base.py:663`), and `_operand`
      (`Py2APK/compiler_j/expr.py:228`); guard `_float_text` (`Py2APK/compiler_j/types.py:731`)
      and `_wide_literal` (`Py2APK/compiler_j/types.py:753`). Register any missing JVM fields in
      `Py2APK/stdlib_cache.py` and `tests/_compile_helpers.py`.
- [x] Add `inf` and `nan` to `_MATH_VALUES` in
      `Py2APK/compiler_j/passes/calls.py` and `_bind_math_from_import` in
      `Py2APK/compiler_j/module.py:1359`. Resolve math constants by import
      binding (supporting `import math as m`, respecting parameter shadowing
      and project `src/math.py`). Accept math constants in dataclass defaults
      and `double` module constants.
- [x] Add `math.isinf`, `math.isnan`, and `math.isfinite` (both `math.fn(x)`
      and `from math import fn`), widening args to `"D"` and building
      `isfinite` from `isNaN` and `isInfinite` (minSdk 21 safe).
- [x] Route scalar `F` and `D` text (`print`, `str`, `repr`, f-strings,
      `%s`/`%r`) through one Python float-text helper in
      `Py2APK/stdlib/py2apk.py` (reusing `_float_text` at
      `Py2APK/stdlib/py2apk.py:671`). Update affected assertions in
      `tests/test_print_call_and_bytes_text.py` and
      `tests/test_cli_compile_fstring.py`.
- [x] Add one CPython-compatible float string parser in
      `Py2APK/stdlib/py2apk.py` and route `_emit_parse_builtin`
      (`Py2APK/compiler_j/calls.py:1213`) and `to_double`
      (`Py2APK/stdlib/py2apk.py:452`) through it.
- [x] Fix `int()` on NaN (`ValueError`) and infinity (`OverflowError`, mapped
      to `ArithmeticException`), and fix float `%` and `//` for non-finite
      operands (typed and untyped). Run `touch Py2APK/stdlib`.

## Phase 3 — Verification and closure

- [x] Run `just jasmin-diff`, explain expected diffs in `evidence.md`, and
      delete `.py2apk/jasmin-baseline.json`.
- [x] Update `docs/covered.md` and `docs/not-covered.md`; run
      `ripwire . --doc-drift --legend=dict` until `drift="0"`.
- [x] Run `just check`, `just lint`, `just test tests/test_pythonic_types.py tests/test_ast_passes.py tests/test_print_call_and_bytes_text.py tests/test_cli_compile_fstring.py tests/test_cli_compile_stdlib.py`,
      and `ripwire . --quality-delta --format=lines`. Do not run
      `just full-test`.
- [x] Run cleanup (`sila clean --repo --dry-run` clean, no leftover temp
      files).
- [x] Record a `sila lesson` or `case`, run `sila facts verify`, write
      `goals/math-special-floats/evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`) and standalone `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `feat:` with
      `(goals/math-special-floats/goal.md)`, certify via
      `sila goals certify`, reconcile `sila goals`, and verify
      `sila goals --json` reports `implemented`, `verified`, and
      `unverified_count: 0`.
