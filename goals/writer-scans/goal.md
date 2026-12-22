# Goal: The scans of the Jasmin writer move to pass 2

## Goal Description

Before the Jasmin writer writes a function, it scans the function
several times. It keeps what it finds in its own variables:

| Scan | What it finds | Kept in |
|---|---|---|
| `_non_final_names` | a local that gets a value two times | `non_final_locals` |
| `_classify_lists` | a list that grows: `ArrayList`, not `int[]` | `mutable_lists`, `field_list_ids` |
| `hints.py` | the type of a local that changes, such as `int` that becomes `Integer` | `local_hints` |

After this goal, a processor of `ast-passes` finds these facts. It is the
last processor on each function. Pass 2 visits children first, so the
body of the function is in its final form when the processor runs. It
writes the facts on the tree.

What we get:

- **No stale state.** `generator-try-except` saves and restores these
  variables around each generator. A stale `non_final_locals` refuses
  correct code today. Facts on the tree cannot go stale.
- **Facts that you can see.** `ast.unparse` shows `$grown[int]` on a list
  local, as it already does on a list field.
- **One place for the walks.**

This goal adds no feature. Each move must keep the compiled output the
same. Move the smallest scan first. `hints.py` MAY stay in the writer if
its type code cannot be shared cleanly. Then write the reason in
`evidence.md`, and the goal closes.

This goal needs `ast-passes` and `generator-try-except`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: ast-passes, generator-try-except
- **Sequence**: 31
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/facts.py
- Py2APK/compiler_j/lambdas.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/hints.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/containers.py
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/generators.py
- tests/test_ast_passes.py
- docs/ast-passes.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/writer-scans/facts.md`](facts.md)
- **Execution Plan**: [`goals/writer-scans/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/writer-scans/goal.md)` or `[goal: writer-scans]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/writer-scans/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
