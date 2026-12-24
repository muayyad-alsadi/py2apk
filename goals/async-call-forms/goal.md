# Goal: Compile more async forms: module-level run, captured locks, and kept tasks that fail

## Goal Description
Three forms of normal asyncio code differ from CPython after `async-pool`:

1. `X: int = asyncio.run(f())` at module level does not compile.
2. A nested `async def` cannot use an outer `sem = asyncio.Semaphore(1)`
   unless the variable has an annotation.
3. A task that a program keeps in a variable, but never awaits, loses its
   error. (`async-pool` repairs the task that is not kept.)

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: async-pool
- **Sequence**: 27
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/comprehensions.py
- Py2APK/compiler_j/passes/closures.py
- Py2APK/compiler_j/module.py
- Py2APK/stdlib/py2apk.py
- tests/idioms/async_call_forms.py
- tests/test_async_await.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/async-call-forms/facts.md`](facts.md)
- **Execution Plan**: [`goals/async-call-forms/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/async-call-forms/goal.md)` or `[goal: async-call-forms]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/async-call-forms/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
