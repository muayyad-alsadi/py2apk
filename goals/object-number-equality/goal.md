# Goal: Compare boxed numbers by exact value, and stop the wraparound of literal `**` and `<<`

## Goal Description
Make `==`, `!=`, `<`, `<=`, `>`, `>=`, `in`, `index`, `remove`, and the keys of
dicts and sets compare numbers by exact value, as CPython does, when a value
is `object`, `T | None`, or an item of a container. Then `1 == 1.0`,
`True == 1`, `{1} == {1.0}`, and `{1: "a"}[1.0]` work, and values above
`2**53` are exact.

Also stop the silent wraparound of `2 ** 40` and `1 << 40`, and of int
arithmetic that goes to a `long`. An untyped `int ** int` gives an `int`.

Do not run this goal at the same time as `sequence-ordering`,
`collection-pop-and-views`, or `async-pool`. They share `compare.py` or
`py2apk.py`. `sequence-ordering` uses the exact order of this goal.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 45
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/compare.py
- Py2APK/compiler_j/expr.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/comprehensions.py
- Py2APK/compiler_j/containers.py
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib_cache.py
- tests/idioms/object_number_equality.py
- tests/test_cli_compile_compare.py
- tests/test_cli_compile_arithmetic.py
- tests/test_cli_compile_collections.py
- tests/test_number_widening.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/object-number-equality/facts.md`](facts.md)
- **Execution Plan**: [`goals/object-number-equality/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/object-number-equality/goal.md)` or `[goal: object-number-equality]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/object-number-equality/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
