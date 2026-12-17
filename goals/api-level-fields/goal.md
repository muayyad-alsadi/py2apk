# Goal: Check minSdkVersion on field reads and class references

## Goal Description

Extend the existing `minSdkVersion` check beyond method, constructor,
static, and `super()` invokes. Reject catalog static field reads
(`getstatic`) and platform class references whose API level is newer than
`minSdkVersion`, using the same clear dotted error that names the member
or class, required API, and configured `minSdkVersion`.

Store platform class introduction levels in the project API table so class
references can be checked. Rebuild stale cached Android API tables without
network access, and document how in-place project indexes gain class rows.

This is a top-5 priority goal from `docs/not-covered.md` and `ROADMAP.md`.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 19
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/jar_index.py
- Py2APK/cli_fetch_platform.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/module.py
- tests/test_cli_compile_calls.py
- tests/test_cli_compile_command.py
- tests/test_jars.py
- docs/covered.md
- docs/not-covered.md
- docs/interals.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/api-level-fields/facts.md`](facts.md)
- **Execution Plan**: [`goals/api-level-fields/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/api-level-fields/goal.md)` or `[goal: api-level-fields]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/api-level-fields/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
