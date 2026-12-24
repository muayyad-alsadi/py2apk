# Goal: Give tuples their own runtime type: hash by value, text, and difference from a list

## Goal Description
A tuple is a plain Java array now. So the JVM cannot see that it is a tuple,
and Java compares and hashes it by identity. This gives silent wrong answers:

1. `(1, 2) in {(1, 2): "x"}` is `False`, and `{(1, 2), (1, 2)}` has 2 items.
2. `[1, 2] == (1, 2)` is `True`.
3. `print((1,))` prints `[1]`.
4. Set operators on `d.items()` cannot work.

After this goal, all four are as in CPython.

**This goal is large.** A tuple goes through most parts of the compiler. Phase
1 chooses the design and measures it before the change.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: object-number-equality, sequence-ordering, collection-pop-and-views
- **Sequence**: 48
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/generic.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/compare.py
- Py2APK/compiler_j/containers.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/infer.py
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib_cache.py
- tests/idioms/tuple_runtime_type.py
- tests/test_cli_compile_collections.py
- tests/test_cli_compile_compare.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/tuple-runtime-type/facts.md`](facts.md)
- **Execution Plan**: [`goals/tuple-runtime-type/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/tuple-runtime-type/goal.md)` or `[goal: tuple-runtime-type]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/tuple-runtime-type/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
