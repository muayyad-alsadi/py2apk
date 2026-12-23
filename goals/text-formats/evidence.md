# Evidence: `str.format`, `format()`, `format_map`, and `%` forms as f-strings

Verdict: PASS

## Implementation Summary

1. **Fixed `fmt_repr_str` `None` bug (standalone commit `4a88c76`)**
   - Guarded `if value is None: return "None"` in `fmt_repr_str`
     (`Py2APK/stdlib/py2apk.py:1057`) and touched `Py2APK/stdlib`.
   - Verified `f"{x!r}"` on `x: str | None = None` prints `None` on the JVM.

2. **Pass-2 processors and shared parser**
   - Added `Py2APK/compiler_j/passes/text_formats.py` with four processors
     registered in `Py2APK/compiler_j/passes/__init__.py` before
     `closures_nested` and `function_facts`: `format_builtin`, `str_format`,
     `str_format_map`, and `percent_format`.
   - Unified extended `%` template parsing (`%(key)...`, `%*`, `%.*`, and
     skipped C length modifiers `%ld`/`%hd`/`%Lf`) in
     `_parse_percent_template(allow_extended=True)` (`Py2APK/compiler_j/types.py`).
   - Added left-to-right tuple pre-evaluation holds
     `((h1 := ...), ..., f"...")[-1]` when arguments are repeated, out of
     order, or unused, and format-then-pad lowering for non-`0` `%*` widths
     so negative widths align left without triggering `fmt_nonneg`.
   - Taught `_Reader` in `Py2APK/compiler_j/infer.py` that `format()`,
     `str.format()`, and `str.format_map()` return `str`.

3. **Tests, idiom, and documentation**
   - Added `tests/idioms/text_formats.py` covering all required forms,
     evaluation order, side-effect logs, shadowed `format`, `%*`/`%.*`,
     negative width/precision, `%s`/`%r` on objects/lists/`T | None`/float,
     `%ld`/`%hd`/`%Lf`, and tuple holds in lambdas, comprehensions,
     generators, and `async def` (53/53 lines match CPython on JVM).
   - Added positive, negative, shadowing, non-literal-receiver, idempotence,
     and registration-order tests in `tests/test_ast_passes.py`, and
     compile-time lowering/rejection tests in `tests/test_cli_compile_fstring.py`.
   - Updated `docs/ast-passes.md`, `docs/covered.md`, `docs/not-covered.md`,
     `README.md`, and `ROADMAP.md`.

## Baseline and Impact Checks

- `sila prime`: ran at `2026-12-24T01:49:40+03:00`.
- `sila recall`: `"format spec"` (5 matches), `"percent formatting"` (5 matches),
  `"str.format"` (5 matches).
- `ripwire . --impact=_parse_percent_spec` and `ripwire . --impact=fmt_repr_str`:
  checked callers before editing.
- `just jasmin-diff`: zero unintended diffs on existing programs (only
  hash-order `$Box9`/`$Box12` swap in untouched `closures_nested`).
- `ripwire . --doc-drift --legend=compact`: `drift="0"`.
- `ripwire . --quality-delta --legend=compact`: 2 non-defect/expected gating
  rows remaining (`format-arity` on the intentional unused-arg test in
  `tests/idioms/text_formats.py:50` and `short-horizon-churn` on unified
  `_parse_percent_template`).

## Validation Results

- `just check`: PASS (`ty check --error-on-warning Py2APK tests`).
- `just lint`: PASS (`ruff check .`).
- Full test suite (`python3 -m unittest discover -s tests -v`): **405 tests,
  all OK** in `sila gate` (7m53.783s; 23/23 pre-push checks passed).
- `tests/idioms/text_formats.py`: JVM output matches CPython byte-for-byte
  (53 lines).
- `sila facts verify`: exit code 0 (204/204 blocks verified).
- Cleanup: removed `.py2apk/jasmin-baseline.json`; `sila clean --repo --dry-run`
  clean.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "text-formats",
  "prime": {
    "ran": true,
    "timestamp": "2026-12-24T01:49:40+03:00"
  },
  "recall": [
    {"query": "format spec", "matches": 5},
    {"query": "percent formatting", "matches": 5},
    {"query": "str.format", "matches": 5}
  ],
  "lessons": [
    {"id": "fact_d14ff003"}
  ],
  "cases": [
    {"id": "fact_2dfbbd73"}
  ],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_197c7926873b"
  }
}
```
