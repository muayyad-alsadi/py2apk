# Goal: Support runtime format templates, *args/**kwargs in str.format, and dynamic tuple % args

## Goal Description

Support non-literal runtime format templates (`local_tmpl.format(...)`,
`local_tmpl.format_map(m)`, `local_tmpl % x`), `*args`/`**kwargs`
unpacking in `str.format`, and variable-length tuple arguments in `%`
formatting.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: pass2-syntax-chores
- **Sequence**: 56
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/expr.py
- Py2APK/compiler_j/passes/text_formats.py
- Py2APK/stdlib/py2apk.py
- tests/idioms/runtime_format_templates.py
- tests/test_cli_compile_fstring.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/runtime-format-templates/facts.md`](facts.md)
- **Execution Plan**: [`goals/runtime-format-templates/plan.md`](plan.md)

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`).
2. Implementation is committed with `[goal: runtime-format-templates]` under `feat:`.
3. Goal is certified with standalone `Verdict: PASS` in `evidence.md`.
4. `sila goals --json` reports `status: "implemented"` and `verification_status: "verified"` with clean `git status`.
