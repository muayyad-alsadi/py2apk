# Goal: Mutate lists in place for `a += b` and `a *= n` instead of rebinding

## Goal Description

Fix the silent aliasing bug where `b = a; a += [2]` (and `a *= 2`,
`t.items += [2]`, `xs[0] += [2]`, and `nonlocal`/`global` lists) leaves
aliases unchanged on the JVM (`[1]` instead of `[1, 2]`), by mutating
growable `ArrayList` targets in place while preserving rebinding for
tuples, `bytes`, `str`, numbers, and `list[T]` parameters (until
`list-param-alias` #42). Also fix list field growth detection for
annotated `__init__` fields (`self.items: list[int] = [1]`) and local
aliases (`b = t.items; b.append(2)`).

Note: do not run in parallel with `dict-merge-op` or
`chained-list-assign`, which edit the same files.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 38
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/passes/statements.py
- Py2APK/compiler_j/passes/closures.py
- Py2APK/compiler_j/hints.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/passes/facts.py
- Py2APK/compiler_j/containers.py
- Py2APK/stdlib/py2apk.py
- tests/idioms/list_iadd.py
- tests/test_cli_compile_collections.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/list-iadd-inplace/facts.md`](facts.md)
- **Execution Plan**: [`goals/list-iadd-inplace/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Cleanup After Implementation
- **Workspace artifacts**: delete build and cache output created by this goal (`dist/`, `bin/`, `sila`, `.cache/`, coverage and profile dumps, `*.test`, `.py2apk/jasmin-baseline.json`) before certification; these are gitignored and must not outlive the work.
- **Temp state**: remove goal-specific temp stores, fixtures, worktrees, and home/XDG sandboxes; no wildcard deletes, remove only what this goal created.
- **Verify**: `sila clean --repo --dry-run` reports nothing attributable to this goal, and `git status` stays clean.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/list-iadd-inplace/goal.md)` or `[goal: list-iadd-inplace]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/list-iadd-inplace/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
