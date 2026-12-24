# Facts: Support dynamic and composed format specs and fix format helper bugs

## Measured

2026-12-24, commit `ef2b8d4` (50+ JVM vs CPython probes during multi-model
critique):
- `format(x, spec_var)` is rejected in Pass 2 (`lower_format_builtin` at
  `Py2APK/compiler_j/passes/text_formats.py:446`).
- Mutable module-level `str` globals used as specs are rejected in Pass 2
  (`text_formats.py`).
- `f"{x:{spec}}"`, `f"{7:{a}5}"`, `f"{x:{s}.2f}"`, `f"{77:5{t}}"`, and
  `f"{x:{s!s}}"` fail to compile.
- **Existing helper bugs on HEAD:**
  - `f"{n:0d}"` / `f"{n:<d}"` (no width): crash in `java.util.Formatter`
  - `f"{w:0=15_.1f}"` (`w = 123456789.0`): JVM `00123_456_789.0` vs CPython
    `0_123_456_789.0`
  - `f"{65:05c}"` / `f"{65:=5c}"`: compile error
  - `f"{7:{w}}"` (`w: int | None`): VerifyError
  - `f"{s:>6}"` (`s: str | None`, value `None`): NullPointerException vs
    CPython `TypeError`
  - `f"{x:5}"` (`x: object`, `3` or `True`): JVM `3    ` / `True ` vs CPython
    `    3` / `    1`
  - `f"{x:.1f}"` (`x: object`, `"2"`): JVM `2.0` vs CPython `ValueError`
  - `f"{x:d}"` (`x: object`, `1.5`): JVM `1` vs CPython `ValueError`
  - `"%.*f" % (1, 16777217)`: JVM `16777216.0` vs CPython `16777217.0`

## Current State

- `_parse_format_spec` (`Py2APK/compiler_j/types.py:1020`) and
  `_plan_format_spec` (`Py2APK/compiler_j/types.py:1163`) parse and plan
  static specs.
- `_parse_formatted_value_spec` (`Py2APK/compiler_j/expr.py:585`) and
  `_formatted_piece` (`Py2APK/compiler_j/expr.py:633`) emit formatted values.
- `lower_format_builtin` (`Py2APK/compiler_j/passes/text_formats.py:446`)
  rejects non-literal `format(x, spec)`.
- `fmt_int` (`Py2APK/stdlib/py2apk.py:1235`) and `fmt_float`
  (`Py2APK/stdlib/py2apk.py:1474`) provide runtime formatting helpers.
- Three existing negative tests assert the old rejections:
  `non_literal_format_spec` in `tests/test_ast_passes.py` and two
  `"requires int"` cases in `tests/test_cli_compile_fstring.py`.

## Constraints

- **Single runtime helper:** add `format_value(value: Object, spec: str) -> str`
  in `Py2APK/stdlib/py2apk.py` dispatching by runtime type to existing
  `fmt_*` helpers (including `z`, `n` in C locale, and `Long`), enforcing the
  `1000000` width/precision limit, and raising CPython-matching `ValueError`
  (`IllegalArgumentException`) and `TypeError`. Run `touch Py2APK/stdlib`.
- **CPython rules:**
  - Empty runtime spec `""` means `str(x)` (`format(True, "") == "True"`,
    `format(True, "5") == "    1"`, `format(None, "") == "None"`).
  - Non-empty spec on `None`, lists, or unsupported objects raises `TypeError`.
  - Evaluate value, apply conversion (`!s`/`!r`/`!a`), then evaluate spec
    pieces left to right once each.
  - `format(7, 5)` raises `TypeError` (non-`str` spec), while `f"{7:{5}}"`
    is valid.
- **Regression guard:** `"%(n)d" % m` with `object` value `1.5` must keep
  printing `1` — the `%` pass must wrap `d`/`i`/`u` values in `int(...)`
  before `object` formatting becomes strict.
- Valid literal specs on static types (and folded immutable module constants
  from `const-format-templates`) keep their existing zero-overhead Jasmin
  output (except `object` values and the listed bug fixes).
- Test `z` with fixed expected text (requires Python 3.11; repo supports
  3.10).
- No new dependency.

## Known Limits (Document in `docs/not-covered.md`)

- Runtime template strings (`tmpl.format(x)` where `tmpl` is a runtime
  variable — requires a full runtime template parser and attribute reflection).
- Custom `__format__` dunder protocol on user classes.
- Fraction grouping (`,.5_f`, newer than Python 3.10 minimum) and negative
  nested `int` width on the static fast path.

## Git Pin Points
- goal created: `d13c7a4`
- goal first verification passed: `b12cdbb`
- goal last verification passed: `b12cdbb`
