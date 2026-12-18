# Evidence: Lower the f-string format spec mini-language

Verdict: PASS

## Implementation Summary

- Parser and planner (`Py2APK/compiler_j/types.py`): added `FormatSpec`,
  `FormatPlan`, `PercentSpec`, `PercentPart`, `_SpecCursor`,
  `_parse_format_spec`, `_plan_format_spec`, and
  `_parse_percent_template`. Supports alignment (`<`, `>`, `=`, `^`),
  single-character fill, signs (`+`, `-`, space), `#`, `0`, literal and
  nested `int` width and precision, `,`/`_` grouping, types `s`, `d`, `b`,
  `o`, `x`, `X`, `e`, `E`, `f`, `F`, `g`, `G`, `%`, `c`, omitted type,
  and constant-template `%` formatting. Rejects `z`, `n`, `%b`,
  `%(name)s`, `*` width/precision, dynamic `%` templates, malformed
  patterns, and invalid type/spec pairs at compile time.
- Runtime helpers and catalog (`Py2APK/stdlib/py2apk.py`,
  `Py2APK/stdlib_cache.py`, `ty-stubs/java/lang.pyi`,
  `ty-stubs/java/util/__init__.pyi`): added `py2apk` helpers (`fmt_bool`,
  `fmt_nonneg`, `fmt_pad`, `fmt_str`, `fmt_repr_str`, `fmt_char`,
  `fmt_pct_char_str`, `fmt_int`, `fmt_float`, `fmt_float_to_int`) using
  `Locale.ROOT` and Unicode code-point counting for string width and
  precision. Updated runtime catalog and `java.lang` / `java.util`
  stubs, and touched `Py2APK/stdlib`.
- F-string and `%` lowering (`Py2APK/compiler_j/expr.py`): extended
  f-string lowering with `!s`, `!r`, and `!a` scalar conversions,
  single-evaluation left-to-right lowering for value and nested `int`
  width/precision, `String.format(Locale.ROOT, ...)` fast paths, and
  `py2apk` helper calls. Added constant-template string-left `%`
  formatting for single operands and tuple literals while keeping numeric
  modulo intact.
- Tests and docs (`tests/test_cli_compile_fstring.py`,
  `tests/_compile_helpers.py`, `docs/covered.md`, `docs/not-covered.md`,
  `README.md`, `ROADMAP.md`): added parser, compile, rejection,
  stdlib-cache, and guarded JVM round-trip tests (including non-US
  default locale verification against CPython oracle). Updated docs with
  the shipped matrix and remaining non-goals with zero drift.

## Verification Results

- `just check`: exit 0, `ty check --error-on-warning Py2APK tests`
  passed.
- `just lint`: exit 0, `ruff check .` passed.
- `python3 -m unittest discover -s tests -p test_cli_compile_fstring.py -v`:
  19 tests, OK.
- `python3 -m unittest discover -s tests -v`: 231 tests, OK.
- `ripwire . --quality-delta --legend=compact`: exit 0, `gating="0"`.
- `ripwire . --doc-drift --legend=compact`: exit 0, `drift="0"`,
  `dated="0"`, `clean="57"`.
- `sila facts verify`: exit 0, 59 / 59 blocks verified (100% integrity).

## Review Follow-up (PR #15, commit 45669c7)

- Omitted-type float text now uses the Python `repr` layout
  (`_python_float_text`, `_double_digits`, `_double_point` in
  `Py2APK/stdlib/py2apk.py`). A `float` (`F`) widens through
  `Float.toString` (`py2apk.fmt_f2d`). The JVM test
  `FormatFloatTextJvmTests` compares 17 double and 11 float values over 9
  specs with CPython, including `1e7`, `1e15`, `1e16`, `1e-4`, `1e-5`,
  `-0.0`, `inf`, and `nan`.
- `!r`, `!a`, `%r`, and `%a` escape what `str.isprintable` rejects, through
  `Character.getType` (`_is_printable`). The same JVM test covers NBSP,
  U+200B, U+2028, U+2029, soft hyphen, U+3000, U+0085, non-BMP text, a
  lone surrogate, U+E0001, and U+F0000.
- `FORMAT_SIZE_LIMIT` (1000000) in `Py2APK/compiler_j/types.py` bounds
  literal width and precision in format specs and `%` templates;
  `py2apk.fmt_nonneg` applies the same bound at run time.
- `Locale.ROOT`, `String.format`, and `String.valueOf` go through `jars.db`
  (`_emit_locale_root`, `_emit_static_call`). `String.valueOf(F)` has a
  runtime row; the test catalog reuses `_RUNTIME_FORMAT_METHODS`.
  `ty-stubs/java/lang.pyi` has `String.valueOf` overloads for `int`,
  `float`, and `object`, one for each catalog row (`I`, `D`, `F`).
- A nested width or precision now runs after the value is stored in a local
  (`_hold_nested_spec`). Width and precision share `_emit_spec_size`.
- Results after the follow-up: `just check` exit 0, `just lint` exit 0,
  `python3 -m unittest discover -s tests -v` 235 tests OK,
  `ripwire . --quality-delta --legend=compact` exit 0 `gating="0"`,
  `ripwire . --doc-drift --legend=compact` `drift="0"`.
- `sila prime` ran at 2026-12-18T01:11:51+03:00 (briefing printed, exit 0).
- `sila facts verify` on 2026-12-18: exit 0, 71 / 71 ledger blocks
  verified. Integrity violations: 0 before (59 / 59 in the first run
  above) and 0 now, so the violation delta is 0. Grounding: 59 of 70
  file-referenced facts grounded; the rest name files that exist only on
  other branches.
- `sila lesson` `fact_726d9ed4` is grounded to `Py2APK/stdlib/py2apk.py`
  and `tests/test_cli_compile_fstring.py`.

## Exact float rounding (orchestrator follow-up, commit 1007e94)

- Before the fix, the CPython-oracle JVM test found 68 mismatches over
  19 tie, large, and negative values. Examples: `f"{2.5:.0f}"` gave `3`
  (CPython `2`), `f"{0.125:.2f}"` gave `0.13` (`0.12`),
  `f"{2.675:.2f}"` gave `2.68` (`2.67`), `f"{-1234.5:.3e}"` gave
  `-1.235e+03` (`-1.234e+03`), and `f"{1.5:.1}"` gave `2.0` (`2e+00`).
- `_fixed_text`, `_exp_text`, and `_format_general` in
  `Py2APK/stdlib/py2apk.py` build Python text from `new BigDecimal(double)`
  with `setScale` or `round(MathContext)` and `RoundingMode.HALF_EVEN`.
  The omitted type with a precision switches to scientific at
  `exp >= precision - 1`, as CPython does.
- A `float` (`F`) value still widens through its shortest decimal text
  (`fmt_f2d`) before rounding, as documented in `docs/not-covered.md`.
- `java.math` rows are in `_RUNTIME_DECIMAL_METHODS` and `_RUNTIME_FIELDS`
  (`Py2APK/stdlib_cache.py`), stubs in `ty-stubs/java/math.pyi`. The test
  catalog reuses them.
- After the fix: 0 mismatches; `just check` and `just lint` exit 0;
  `python3 -m unittest discover -s tests -v` 235 tests OK;
  `ripwire . --quality-delta --legend=compact` exit 0 `gating="0"`;
  `ripwire . --doc-drift --legend=compact` `drift="0"`.
- `sila facts verify` at 2026-12-18T01:32+03:00: exit 0, 73 / 73 blocks
  verified, integrity violations 0 (delta 0). `sila lesson`
  `fact_4e8450d1` is grounded to `Py2APK/stdlib/py2apk.py` and
  `tests/test_cli_compile_fstring.py`.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "format-specs",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "format spec f-string Java Locale", "matches": 5},
    {"query": "python float repr shortest Double.toString", "matches": 5}
  ],
  "memos": [],
  "lessons": [{"id": "fact_726d9ed4"}, {"id": "fact_4e8450d1"}],
  "cases": [{"id": "fact_faffaf07"}, {"id": "fact_9f8f30cc"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_f712b68b1bbe"
  }
}
```

Case `fact_9f8f30cc` (recorded 2026-12-18, `Grounding: grounded`) is
grounded to `Py2APK/compiler_j/types.py`, `Py2APK/compiler_j/expr.py`,
`Py2APK/stdlib/py2apk.py`, and `tests/test_cli_compile_fstring.py`. The
older case `fact_faffaf07` has no file grounding; the new case replaces it as
the grounded record. Full suite after the stub and `_strip_g_zeros` change:
235 tests, OK.
