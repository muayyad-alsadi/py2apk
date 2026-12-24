# Goal: Support async generator aclose(), async for break cleanup, and contextlib.aclosing

## Goal Description
Close async generators cleanly on aclose(), early break in async for on temporary generators, and contextlib.aclosing, running active finally and async with cleanup.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: generator-close
- **Sequence**: 48
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/generators.py
- Py2APK/compiler_j/loops.py
- Py2APK/stdlib/contextlib.py
- tests/idioms/async_generator_close.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/async-generator-close/facts.md`](facts.md)
- **Execution Plan**: [`goals/async-generator-close/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Cleanup After Implementation
- **Workspace artifacts**: delete build and cache output created by this goal (`dist/`, `bin/`, `sila`, `.cache/`, coverage and profile dumps, `*.test`) before certification; these are gitignored and must not outlive the work.
- **Temp state**: remove goal-specific temp stores, fixtures, worktrees, and home/XDG sandboxes; no wildcard deletes, remove only what this goal created.
- **Verify**: `sila clean --repo --dry-run` reports nothing attributable to this goal, and `git status` stays clean.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/async-generator-close/goal.md)` or `[goal: async-generator-close]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/async-generator-close/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
