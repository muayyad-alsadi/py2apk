# Goal: Lower the f-string format spec mini-language

## Goal Description

Expand f-string format-spec lowering beyond `:s`, `:d`, decimal width on
`d`, and precision on `f`. Support fill and alignment (`<`, `>`, `^`), sign
(`+`, `-`, space), grouping (`,` and `_` where representable), alternate
form (`#`), zero-padding, conversions (`!s`, `!a`, `!r` where
representable), nested fields, attribute/index fields, remaining type codes
(`b`, `o`, `x`, `X`, `e`, `E`, `g`, `G`, `c`, `%`), and `%` printf-style
string formatting. Reject combinations that have no faithful Java mapping.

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
- tests/test_cli_compile_fstring.py
- docs/covered.md
- docs/not-covered.md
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
