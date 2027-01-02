# Facts: Support runtime format templates, *args/**kwargs in str.format, and dynamic tuple % args

## Current State (Verified)

- `docs/not-covered.md:142-145` and `ROADMAP.md:139-140` list runtime
  non-literal templates (`local_tmpl.format(...)`, `local_tmpl % x`) and
  `*args`/`**kwargs` in `str.format` as unsupported
  (`tests/test_cli_compile_fstring.py:700, 710`).
- `format_value` (`Py2APK/stdlib/py2apk.py:3278`) already implements
  runtime format-spec parsing for a single value, but no runtime
  template parser exists for `{field:spec}` or `%` templates.

## Design & Constraints

- Hard prerequisite (why split from `pass2-syntax-chores`): requires a
  runtime Python `str.format` / `%` template parser in
  `Py2APK/stdlib/py2apk.py` with positional, keyword, attribute/index
  lookup, and CPython error semantics.
- Keep compile-time literal/module-constant template lowering untouched
  as the fast path.
- Touch `Py2APK/stdlib` after editing `Py2APK/stdlib/py2apk.py`.

## Git Pin Points
- goal first verification passed: `2ee89a1`
- goal last verification passed: `2ee89a1`
