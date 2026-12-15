# Goal: Allow an import inside a function

## Goal Description
An `import` or `from ... import` inside a function or method body resolves like a module import.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 10
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required
- **Cross-Goal Notes**: No code dependency on sibling goals. The end-to-end `urlopen` sample uses this goal together with `gzip-decompress`. `tests/test_cli_compile_stdlib.py`, `docs/covered.md`, and `docs/not-covered.md` are shared with sibling goals.

## Files to Touch
- Py2APK/compiler_j/module.py
- tests/test_cli_compile_stdlib.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/function-import/facts.md`](facts.md)
- **Execution Plan**: [`goals/function-import/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/function-import/goal.md)` or `[goal: function-import]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/function-import/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
