# Goal: Compile again when the compiler changes, and after a failed stdlib build

## Goal Description
Now a new Py2APK keeps the old `.j` files of a project and of the stdlib cache.
The next run mixes old and new code, and gives `NoSuchMethodError` or a wrong
answer. Also, after a stdlib build that fails, the next run takes the old
cache as good. A test can then pass with old code.

After this goal, a changed compiler rebuilds both, and a failed build stays
failed until it is repaired. `async-pool` needs this goal. Do it before each
goal that edits `Py2APK/stdlib`.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 20
- **Shape**: ship
- **Tier**: immediate
- **Memory Protocol**: required

## Files to Touch
- Py2APK/cli_compile.py
- Py2APK/stdlib_cache.py
- tests/test_async_runtime.py
- tests/test_cli_compile_command.py
- docs/agents/python.md
- AGENTS.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/compiler-rebuild-stamp/facts.md`](facts.md)
- **Execution Plan**: [`goals/compiler-rebuild-stamp/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/compiler-rebuild-stamp/goal.md)` or `[goal: compiler-rebuild-stamp]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/compiler-rebuild-stamp/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
