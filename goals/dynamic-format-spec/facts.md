# Facts: Support dynamic format spec strings in `format(x, spec)` and f-strings

## Measured

2026-12-24, commit `d13c7a4`, discovered during the `text-formats`
multi-model critique:
- `spec = ".2f"; f"{x:{spec}}"` fails with
  `nested format width requires int, got Ljava/lang/String;`.
- `format(x, spec)` with a non-literal `spec` variable is rejected
  because `_parse_format_spec` (`Py2APK/compiler_j/types.py:820`) only
  supports `int` nested fields for width and precision.

## Current State

- Format specs are parsed at compile time in `types.py:820` and emitted
  in `expr.py:569`.
- `Py2APK/stdlib/py2apk.py` already holds runtime formatting helpers.

## Constraints

- `format(x, spec_var)` and `f"{x:{spec_var}}"` with a runtime `str`
  format spec match CPython for `int`, `float`, and `str` values.
- Compile-time literal format specs (and module-level constant specs folded by
  `const-format-templates`) keep their existing zero-overhead Jasmin output.
- No new dependency.
