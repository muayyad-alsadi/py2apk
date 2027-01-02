# Plan: Support runtime format templates, *args/**kwargs in str.format, and dynamic tuple % args

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests

- [x] Claim the goal lock, run `sila prime` and `sila recall`, and take
      a `PYTHONHASHSEED=0 just jasmin-snapshot`.
- [x] Add `tests/idioms/runtime_format_templates.py` covering
      `local_tmpl.format(...)`, `local_tmpl.format_map(m)`,
      `local_tmpl % x`, `tmpl.format(*args, **kwargs)`, and dynamic
      tuple `%` args; update `tests/test_cli_compile_fstring.py:700,710`.

## Phase 2 — Implementation

- [x] Add runtime `str_format` and `percent_format` helpers in
      `Py2APK/stdlib/py2apk.py` reusing `format_value`
      (`Py2APK/stdlib/py2apk.py:3278`). Run `touch Py2APK/stdlib`.
- [x] Route non-literal templates, `*args`/`**kwargs` format calls, and
      variable-length tuple `%` RHS to the runtime helpers in
      `Py2APK/compiler_j/passes/text_formats.py` and `expr.py`.

## Phase 3 — Verification and closure

- [x] Run `just jasmin-diff`, update `docs/covered.md`,
      `docs/not-covered.md`, and `ROADMAP.md`, run `just check`,
      `just lint`, targeted `just test` (`test_cli_compile_fstring.py`,
      `test_ast_passes.py`, `test_pythonic_types.py`), and close via
      Sila.
