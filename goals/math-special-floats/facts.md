# Facts: Support `math.inf`, `math.nan`, and `float('inf')` / `float('nan')`

## Measured

2026-12-22, during the `ast-passes` multi-model critique:
- Adding `math.inf` and `math.nan` as plain float constants produces
  invalid Jasmin bytecode today.
- `float("inf")` and `float("nan")` fail at run time.
- [docs/not-covered.md](../../docs/not-covered.md) lists `math.inf` and
  `math.nan` as unsupported.

## Current State

- `_MATH_VALUES` (`Py2APK/compiler_j/comprehensions.py:79`) currently
  maps `math.pi`, `math.e`, and `math.tau`.
- `_bind_math_from_import` (`Py2APK/compiler_j/module.py:1079`) binds
  `from math import ...` names.
- Double literals in Jasmin need valid JVM instructions (for example
  `getstatic java/lang/Double/POSITIVE_INFINITY D`,
  `getstatic java/lang/Double/NEGATIVE_INFINITY D`, and
  `getstatic java/lang/Double/NaN D`) rather than raw `ldc2_w inf` or
  `ldc2_w nan`.

## Constraints

- Compiled JVM output for `math.inf`, `-math.inf`, `math.nan`,
  `float("inf")`, `float("-inf")`, and `float("nan")` matches CPython
  (including `str()`, comparisons, and `math.isinf` / `math.isnan` if
  supported).
- No new dependency.
