# Goal: Support dict merge operators d1 | d2 and d1 |= d2

## Goal Description
Support PEP 584 dict union (d1 | d2) and in-place dict update (d1 |= d2) on
typed dicts and untyped `object | object` values (such as dicts from
`json.loads`), matching CPython on key order, mixed value types, empty dict
operands, in-place alias mutation (Name, Attribute, Subscript, and
nonlocal/global targets), and `@property` setter store-back (with compile
errors on read-only properties).

## Dependencies & Execution Order
- **Mode**: Independent (coordinates with `list-iadd-inplace` — do not run in
  parallel; both edit `module.py`, `containers.py`, and `passes/closures.py`)
- **Depends On**: none
- **Sequence**: 40
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/containers.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/places.py
- Py2APK/compiler_j/expr.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/passes/closures.py
- Py2APK/stdlib/py2apk.py
- tests/idioms/dict_merge.py
- tests/test_cli_compile_collections.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/dict-merge-op/facts.md`](facts.md)
- **Execution Plan**: [`goals/dict-merge-op/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/dict-merge-op/goal.md)` or `[goal: dict-merge-op]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/dict-merge-op/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
