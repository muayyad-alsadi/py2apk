# Facts: Support non-finite floats, Python float text, and math predicates

## Measured

2026-12-24, commit `9f25f86` (75+ JVM vs CPython probes during multi-model
critique):
- `math.inf` and `math.nan` produce invalid Jasmin (`ldc inf` / `ldc2_w inf`);
  `1e400` and `1e999` also fail (`ldc inf` / VerifyError).
- `float("inf")`, `float("-inf")`, `float("nan")`, `float("infinity")`,
  `double("inf")`, and dynamic `float(obj)` raise `NumberFormatException`
  (Java only accepts exact `"Infinity"` and `"NaN"`, accepts Java-only
  `"1.5f"` / `"0x1p3"`, and rejects `"1_000.5"`).
- `print(x)`, `str(x)`, `repr(x)`, and `f"{x}"` print `Infinity` and `NaN`
  (and `1.0E20` instead of `1e+20`), while `[x]` and `f"{x:.2f}"` already use
  Python formatting.
- `math.isinf`, `math.isnan`, and `math.isfinite` fail to compile.
- `int(float("nan"))` returns `0` with no error (CPython raises `ValueError`;
  `int(inf)` raises `OverflowError`).
- Float `%` and `//` give wrong results on non-finite operands (`5.0 % inf`
  gives NaN instead of `5.0`; `-5.0 // inf` gives `-0.0` instead of `-1.0`;
  `inf // 2.0` gives infinity instead of `nan`).
- `import math as m; m.pi` fails; a parameter named `math` is still replaced;
  dataclass defaults of `math.pi` and `double` module constants fail.

## Current State

- `_MATH_VALUES` is in `Py2APK/compiler_j/passes/calls.py:14` (`ast-passes`
  has landed); `_bind_math_from_import` is in
  `Py2APK/compiler_j/module.py:1359`.
- Float/double literals emit in three places:
  - `_constant` (`Py2APK/compiler_j/base.py:469`, `"F"` via `ldc`)
  - `_expression_as` (`Py2APK/compiler_j/base.py:663`, `"D"` via `ldc2_w`)
  - `_operand` (`Py2APK/compiler_j/expr.py:228`, `"D"` via `ldc2_w`)
  backed by `_float_text` (`Py2APK/compiler_j/types.py:764`) and
  `_wide_literal` (`Py2APK/compiler_j/types.py:753`).
- `float(str)` and `double(str)` lower in `_emit_parse_builtin`
  (`Py2APK/compiler_j/calls.py:1213`); dynamic `float(obj)` uses `to_double`
  (`Py2APK/stdlib/py2apk.py:452`).
- `_float_text` (`Py2APK/stdlib/py2apk.py:671`) already formats `inf`, `-inf`,
  and `nan`.
- `Double.isNaN(D)Z` and `Double.isInfinite(D)Z` are already in
  `Py2APK/stdlib_cache.py` (Android API 1). `Double.isFinite` requires API 24,
  whereas templates target minSdk 21.
- `tests/test_ast_passes.py` currently asserts `from math import inf` and
  `nan` fail (`test_math_from_import_rejects_unknown_and_specials`).

## Constraints

- Emit `getstatic java/lang/Float/... F` for `"F"` and
  `getstatic java/lang/Double/... D` for `"D"` (`POSITIVE_INFINITY`,
  `NEGATIVE_INFINITY`, `NaN`) from one shared helper at all three literal
  sites.
- Implement `math.isfinite` using `isNaN` and `isInfinite` (API 1, safe for
  minSdk 21), not `Double.isFinite`.
- Run `touch Py2APK/stdlib` after editing `Py2APK/stdlib/py2apk.py`.
- Compiled JVM output matches CPython for `math.inf`, `-math.inf`,
  `math.nan`, `-math.nan`, `1e400`/`1e999`, `float(...)`/`double(...)`,
  `math.isinf`/`isnan`/`isfinite`, `print`/`str`/`repr`/f-strings, `int()`,
  and float `%`/`//`.
- No new dependency.

## Known Limits (Document in `docs/not-covered.md`)

- `math.isclose` (waits on `call-forms` keyword defaults).
- `min`/`max` with NaN (CPython depends on argument order; Java returns NaN),
  NaN identity in containers (`x in [x]`), boxed `py2apk.order` NaN ordering,
  32-bit `float` overflow (`1e40`), and `math.sqrt(-1.0)`/`math.log(0.0)`
  domain errors.

## Git Pin Points
- goal created: `903184c`
- goal claimed: `9ac6feb`
- goal first verification passed: `b12cdbb`
- goal last verification passed: `b12cdbb`
