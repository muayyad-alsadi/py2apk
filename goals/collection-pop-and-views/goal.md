# Goal: Support `dict.popitem()`, `set.pop()`, and set operations on `dict.keys()`

## Goal Description
Add `dict.popitem()` and `set.pop()`, and make `d.keys()` a full set operand:
`|`, `&`, `-`, and `^` on either side, `s |= d.keys()` and the other in-place
forms, `isdisjoint`, and as an argument of the set methods.

The same functions have more faults, and this goal repairs them too:
`(k, v) in d.items()`, `sorted()` and `str.join()` on views, a set result
with two item types, inline `set()` operands, and `-`, `&`, `^`, `pop`,
`popitem`, and `isdisjoint` on untyped sets and dicts.

Do not run this goal at the same time as `object-number-equality`,
`sequence-ordering`, or `async-pool`. They share `py2apk.py`.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 47
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/containers.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/expr.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/comprehensions.py
- Py2APK/compiler_j/calls.py
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib_cache.py
- tests/idioms/collection_pop_views.py
- tests/test_cli_compile_collections.py
- tests/test_cli_compile_compare.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/collection-pop-and-views/facts.md`](facts.md)
- **Execution Plan**: [`goals/collection-pop-and-views/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/collection-pop-and-views/goal.md)` or `[goal: collection-pop-and-views]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/collection-pop-and-views/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
