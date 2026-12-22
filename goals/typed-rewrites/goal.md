# Goal: Property setter, set operators, and slice assignment

## Goal Description

These forms do not compile today. Each one becomes a method call or a
helper call. Unlike the other processor goals, these need the type of an
expression: is `t` a class with a setter for `v`? Is `a` a `set`?

| Form | What it becomes |
|---|---|
| `t.v = 5`, with `@v.setter` | a call of the setter method |
| `a \| b`, `a & b`, `a - b`, `a ^ b` on sets | a helper in `py2apk.py` |
| `a \|= b` and the others | the same helper, then an assignment |
| `items[0:2] = [9]` | a helper in `py2apk.py` |

This goal also decides where three rewrites go that the Jasmin writer
does today. They work now, and they need a type too:

| Rewrite | Function |
|---|---|
| `zip(a, b)` becomes a list built by index | `_zip_call`, `builtins.py:318` |
| `sum`, `any`, and others over a generator become a loop | `_each_value`, `builtins.py:204` |
| `-x` becomes `x * -1` | `_times_minus_one`, `expr.py:108` |

One goal, because all of them need the same new part: a processor that
asks for the type of one expression.

**Where the work goes.** Phase 1 tests if a processor can get the type,
from `_local_types`, from the annotations of pass 1, and from the index.
If it cannot, do these changes in the Jasmin writer, which knows each
type. The goal closes in both cases. Write the reason in `evidence.md`.
The three rewrites of the writer follow the same choice: they move to
pass 2, or they stay in the writer, and `evidence.md` says which.

This goal needs `ast-passes`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: ast-passes
- **Sequence**: 30
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/typed.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/builtins.py
- Py2APK/compiler_j/expr.py
- Py2APK/stdlib/py2apk.py
- tests/test_ast_passes.py
- tests/idioms/typed_rewrites.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/typed-rewrites/facts.md`](facts.md)
- **Execution Plan**: [`goals/typed-rewrites/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/typed-rewrites/goal.md)` or `[goal: typed-rewrites]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/typed-rewrites/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
