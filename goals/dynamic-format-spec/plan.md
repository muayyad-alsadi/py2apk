# Plan: Support dynamic and composed format specs and fix format helper bugs

Read [facts.md](facts.md) first. Do not run in parallel with
`math-special-floats`, `builtin-next`, `keyerror-message`, or
`set-comparisons`.

## Phase 1 — Baseline and tests first

- [x] Claim the goal lock (`sila goals claim dynamic-format-spec`), run
      `sila prime` and record the time. Run `sila recall` for `format spec`.
      Run `ripwire . --impact=` with `--format=lines --limit=20` on
      `_parse_format_spec`, `_plan_format_spec`, `_formatted_piece`,
      `lower_format_builtin`, `fmt_int`, and `fmt_float`.
- [x] Run `just jasmin-snapshot` **before** adding the failing idiom file.
- [x] Add `tests/idioms/dynamic_format_spec.py` covering:
      - whole spec from local, parameter, field, call, concat, ternary,
        f-string, and mutable `global`
      - composed/mixed specs: `{a}5`, `{s}.2f`, `5{t}`, `{w}{w}`, `{s!s}`,
        `{w:>{d}}`
      - `format(x, spec)`, f-strings, `"{:{}}".format(...)`, `format_map`
      - `int`, `long`, `float`, `double`, `bool`, `str`, `object`, `T | None`,
        empty spec `""` on each type, list, and `None`, `!s`/`!r`/`!a`
      - `ValueError` and `TypeError` cases with message text, evaluation
        order with side effects, lambda/generator/`async def`, unannotated
        return of `format(x, s)`
      - all 9 helper bugs from `facts.md` (and `"%(n)d" % m` regression guard).
      Confirm it fails today.
- [x] Add a seeded differential test (~600 `(value, spec)` pairs through the
      runtime helper in one JVM run, Python 3.10-compatible specs) plus fixed
      expected-text tests for `z`, and update the 3 obsolete rejection tests
      in `tests/test_ast_passes.py` and `tests/test_cli_compile_fstring.py`
      (keeping `format(7, 5)` and `format(x, n)` rejections).

## Phase 2 — Fix existing helpers (separate `fix:` commit)

- [x] Fix `_plan_int_spec` (`<` / `0` without width; allow `0` and `=` with
      `c`), `fmt_int` (`Py2APK/stdlib/py2apk.py:1235`) and `fmt_float`
      (`Py2APK/stdlib/py2apk.py:1474`) (`0=` zero-fill grouping), and
      `fmt_str` (`None` raises `TypeError`).
- [x] Update the `%` pass in `Py2APK/compiler_j/passes/text_formats.py`: wrap
      `d`/`i`/`u` values in `int(...)` (preserving `"%(n)d" % m`), use
      `double(...)` for float codes (fixing `"%.*f" % (1, 16777217)`), and
      handle negative `%0*d` width if small.

## Phase 3 — Runtime helper and dynamic dispatch

- [x] Add the runtime `format_value(value, spec)` helper in
      `Py2APK/stdlib/py2apk.py` (supporting `int`, `long`, `float`, `double`,
      `bool`, `str`, `None`, `Object`, `z`, `n` in C locale, digit/size check
      <= `1000000`, and CPython error messages). Add any new Java method rows
      to `Py2APK/stdlib_cache.py`. Run `touch Py2APK/stdlib`.
- [x] Update `lower_format_builtin`
      (`Py2APK/compiler_j/passes/text_formats.py:446`) for non-literal specs
      (preserving non-`str` spec rejection), and let `const_template` pass
      mutable module globals through in spec slots (keeping template
      rejection).
- [x] Update `Py2APK/compiler_j/types.py` (`_parse_format_spec:1020`,
      `_plan_format_spec:1163`) and `Py2APK/compiler_j/expr.py`
      (`_parse_formatted_value_spec:585`, `_formatted_piece:633`): keep
      static zero-overhead fast path when spec parses statically and every
      nested field has exact type `I`; dispatch all other dynamic/mixed/
      `object`/`long`/literal `z`/`n` specs to `format_value` in
      left-to-right order.

## Phase 4 — Verification and closure

- [x] Run `just jasmin-diff` (only `object` values and the listed bug fixes
      may differ) and delete `.py2apk/jasmin-baseline.json`.
- [x] Update `docs/covered.md`, `docs/not-covered.md`, `docs/ast-passes.md`,
      `README.md`, and `ROADMAP.md`; run `ripwire . --doc-drift --legend=dict`
      (zero new drift).
- [x] Run `just check`, `just lint`,
      `just test tests/test_ast_passes.py tests/test_cli_compile_fstring.py tests/test_pythonic_types.py`,
      and `ripwire . --quality-delta --format=lines`. Do not run
      `just full-test`.
- [x] Run cleanup (`sila clean --repo --dry-run` clean, no leftover temp
      files).
- [x] Record a `sila case` or `lesson`, run `sila facts verify`, write
      `goals/dynamic-format-spec/evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`) and standalone `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `feat:` with
      `(goals/dynamic-format-spec/goal.md)`, certify via `sila goals certify`,
      reconcile `sila goals`, and verify `sila goals --json` reports
      `implemented`, `verified`, and `unverified_count: 0`.
