# Goal: Support bytes percent formatting including %b

## Goal Description

Support `bytes % values` templates (including `b"%b"`, `b"%s"`, `b"%d"`,
`b"%x"`, `b"%f"`, and `b"%%"`), matching CPython's PEP 461 semantics.
`str % x` intentionally keeps rejecting `"%b"` because CPython raises
`ValueError` for `%b` on `str`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: text-formats
- **Sequence**: 51
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/expr.py
- Py2APK/compiler_j/passes/text_formats.py
- Py2APK/stdlib/py2apk.py
- tests/idioms/bytes_percent_format.py
- tests/test_cli_compile_fstring.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/bytes-percent-format/facts.md`](facts.md)
- **Execution Plan**: [`goals/bytes-percent-format/plan.md`](plan.md)

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`).
2. Implementation is committed with `[goal: bytes-percent-format]` under `feat:` or `fix:`.
3. Goal is certified with standalone `Verdict: PASS` in `evidence.md`.
4. `sila goals --json` reports `status: "implemented"` and `verification_status: "verified"` with clean `git status`.
