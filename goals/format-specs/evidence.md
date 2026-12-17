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

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "format-specs",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "format spec f-string Java Locale", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_faffaf07"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_f712b68b1bbe"
  }
}
```
