# Goal: Initialize conditionally born locals once at method entry

## Goal Description
Commit `967b0f7` (`async-with`) already moved `try`-born local defaults to
method entry, fixing the original loop-reset bug. However, no sync regression
tests lock in that fix, dead `mark` plumbing remains in `_run_body` and
`_define_born`, and locals first assigned in `except`, `else`, `finally`, `if`,
or loop bodies still trigger JVM `VerifyError`. This goal adds the missing
sync/async/context-manager regression tests, initializes all conditionally
born locals once at method entry via `_new_local`, and emits a compile-time
warning when a conditionally born local may be read before assignment.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 34
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/passes/facts.py
- Py2APK/compiler_j/exceptions.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/generators.py
- tests/idioms/try_loop_locals.py
- tests/test_try_exits.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/try-loop-local-reset/facts.md`](facts.md)
- **Execution Plan**: [`goals/try-loop-local-reset/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Cleanup After Implementation
- **Workspace artifacts**: delete build and cache output created by this goal (`.py2apk/jasmin-baseline.json`, `dist/`, `bin/`, `sila`, `.cache/`, coverage and profile dumps, `*.test`) before certification; these are gitignored and must not outlive the work.
- **Temp state**: remove goal-specific temp stores, fixtures, worktrees, and home/XDG sandboxes; no wildcard deletes, remove only what this goal created.
- **Verify**: `sila clean --repo --dry-run` reports nothing attributable to this goal, and `git status` stays clean.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/try-loop-local-reset/goal.md)` or `[goal: try-loop-local-reset]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/try-loop-local-reset/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
