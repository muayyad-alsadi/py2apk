# Goal: Two AST passes, with processors that anyone can add

## Goal Description

Many forms of Python do not compile today. Most of them can be written as
a simpler form that compiles now. A small function can do this on the
Python syntax tree, before the compiler writes Jasmin. We call this
function a processor. This goal adds the place for processors, and the
first five processors.

```python
register_processor("chained_in", is_chained_in, lower_chained_in)
```

- `name`: shows in error messages and in tests. A test can turn one
  processor off.
- `is_applicable(node) -> bool`: a quick check of one node. For most nodes
  it returns `False`.
- `process(node, ctx) -> node | list[stmt]`: returns the new form.

**The number of passes is always 2, also with 1000 processors.**

| Pass | What it does |
|---|---|
| 1 | `infer_types`, as now. It writes the types into the tree. |
| 2 | One walk, children first. On each node, run each processor whose check is true, in the order of registration. |

`rewrite_calls` is a second walk now. Its rewrites become processors of
pass 2, so the count stays at 2.

The first processors. Each one fails today ([facts](facts.md#measured)):

```python
print(1 < x in items)            # a chain with `in`
print(0, *items)                 # a value before the starred list
print(list(map(add, a, b)))      # map with two lists
print(list(filter(None, items))) # filter with None
from math import pi              # a name from math
```

These goals add more processors, and they need this goal:
`async-with`, `async-suspend`, `closures`, `call-forms`, `text-formats`,
and `typed-rewrites`.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 22
- **Shape**: ship
- **Tier**: immediate
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/calls.py
- Py2APK/compiler_j/passes/sugar.py
- Py2APK/compiler_j/comprehensions.py
- Py2APK/compiler_j/compiler.py
- Py2APK/compiler_j/indexer.py
- tests/test_ast_passes.py
- tests/idioms/ast_sugar.py
- docs/ast-passes.md
- docs/README.md
- docs/covered.md
- docs/not-covered.md
- AGENTS.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/ast-passes/facts.md`](facts.md)
- **Execution Plan**: [`goals/ast-passes/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/ast-passes/goal.md)` or `[goal: ast-passes]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/ast-passes/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
