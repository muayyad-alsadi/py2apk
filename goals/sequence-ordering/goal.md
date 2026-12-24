# Goal: Order lists, tuples, and bytes with `<`, `<=`, `>`, `>=`, `sorted`, `min`, and `max`

## Goal Description
Compare lists, tuples, and bytes item by item, as CPython does, for typed and
`object` values. Use the same order in `sorted`, `list.sort`, `min`, and
`max`, for items and for the results of `key=`. Then
`sorted([(2, "b"), (1, "a")])`, `sorted(d.items())`, and
`sorted(ws, key=lambda w: (-len(w), w))` work.

`sorted` also accepts `bool` and `object` items. Two `str` compare by code
point, so an emoji comes after `"\uFFFF"`.

This goal needs the exact number rules of `object-number-equality`. Do not
run it at the same time as `collection-pop-and-views` or `async-pool`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: object-number-equality
- **Sequence**: 46
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/compare.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/lambdas.py
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib_cache.py
- tests/idioms/sequence_ordering.py
- tests/test_cli_compile_compare.py
- tests/test_cli_compile_collections.py
- tests/test_cli_compile_lambda.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/sequence-ordering/facts.md`](facts.md)
- **Execution Plan**: [`goals/sequence-ordering/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/sequence-ordering/goal.md)` or `[goal: sequence-ordering]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/sequence-ordering/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
