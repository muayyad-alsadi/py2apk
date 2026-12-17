# Goal: Lower the f-string format spec mini-language

## Goal Description

Lower Python f-string format specs and string-left `%` formatting for the
typed subset. Support the Python format spec grammar
`[[fill]align][sign][z][#][0][width][grouping][.precision][type]` with
these choices:

- Alignment: `<`, `>`, `=`, and `^`; default alignment by value kind.
- Fill: one character; default space.
- Sign: `+`, `-`, and space.
- Flags, width, grouping, precision: `#`, zero pad, literal and nested
  `int` width and precision, and `,`/`_` grouping where Python permits it.
- Types: `s`, `d`, `b`, `o`, `x`, `X`, `e`, `E`, `f`, `F`, `g`, `G`, `%`,
  `c`, and an omitted type.
- Conversions: `!s`, `!r`, and `!a` for the supported scalar set.
- Fields: attribute, index, and call fields that existing expression
  lowering supports. Nested fields are supported only for width and
  precision.

For `%` formatting, accept a constant `str` left operand with one
operand or a tuple literal right operand. Support `%%`, the conversions
and flags listed in `facts.md`, and literal width and precision.

Use Python semantics. Use `Locale.ROOT` and helpers where Java
`Formatter` differs from Python. Give source-located compile-time errors
for unsupported specs, conversions, type combinations, and malformed
patterns. Reject forms that have no faithful mapping instead of silently
changing output.

Out of scope: `str.format`, the `format()` builtin, `%(name)s` mapping
formatting, `*` width or precision, `z`, `n`, `%b` in `%` formatting,
formatting bytes, and `repr`/`ascii` for floats, bytes, objects, arrays,
or tuples. Record these gaps in `docs/not-covered.md`.

This is a top-5 priority goal from `docs/not-covered.md` and `ROADMAP.md`.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 20
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/expr.py
- Py2APK/compiler_j/base.py
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib_cache.py
- ty-stubs/java/lang.pyi
- ty-stubs/java/util/__init__.pyi
- tests/test_cli_compile_fstring.py
- docs/covered.md
- docs/not-covered.md
- README.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/format-specs/facts.md`](facts.md)
- **Execution Plan**: [`goals/format-specs/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/format-specs/goal.md)` or `[goal: format-specs]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/format-specs/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
