# Goal: Fix chained assignment of mutable containers (`a = b = [1]`, `[]`, `{}`, `set()`)

## Goal Description
Fix silent wrong output and compile refusals when chained targets share one
mutable list, dict, or set (`a = b = [1]`, `a = b = []`, `a = b = {}`,
`a = b = set()`, `xs = [1]; a = b = xs`, `a = b = c = [1]`,
`self.p = self.q = [1]`, `a = t.items = [1]`, `a = (b := [1])`) across all
mutation forms (`append`, `+=`, `*=`, `del`, slice assignment, `sort`,
nested `def` / `nonlocal` / `lambda` captures). Uses a Pass-2 `chained_assign`
processor plus alias-group merging across branches, shared empty-container
hints, field-alias linking, `_conditional` sink clearing, and clear rejection
for dict-slot list growth.

## Dependencies & Execution Order
- **Mode**: Independent (do not run in parallel with `list-param-alias`;
  both edit `collections.py` / `passes/facts.py` / `hints.py`)
- **Depends On**: none
- **Sequence**: 41
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/statements.py
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/facts.py
- Py2APK/compiler_j/hints.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/expr.py
- Py2APK/compiler_j/places.py
- Py2APK/compiler_j/collections.py
- tests/idioms/chained_list_assign.py
- tests/test_ast_passes.py
- tests/test_writer_scans.py
- tests/test_cli_compile_collections.py
- docs/covered.md
- docs/not-covered.md
- docs/ast-passes.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/chained-list-assign/facts.md`](facts.md)
- **Execution Plan**: [`goals/chained-list-assign/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/chained-list-assign/goal.md)` or `[goal: chained-list-assign]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/chained-list-assign/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
