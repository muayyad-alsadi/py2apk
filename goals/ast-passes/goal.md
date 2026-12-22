# Goal: Two AST passes, with processors that anyone can add

## Goal Description

The Jasmin writer rewrites some forms of Python into simpler Python while
it writes Jasmin. Other forms do not compile, but each one has a simpler
form that compiles now. A small function, a processor, can do both kinds
of work on the Python syntax tree, before the writer runs. This goal adds
the place for processors, and gives it real users at once.

```python
register_processor("chained_in", is_chained_in, lower_chained_in)
```

- `name`: shows in error messages and in tests. A test can turn one
  processor off.
- `is_applicable(node) -> bool`: a quick check of one node. For most nodes
  it returns `False`.
- `process(node, ctx) -> node | list[stmt]`: returns the new form.

**The number of walks of the tree is always 2, also with 1000
processors.**

| Pass | What it does |
|---|---|
| 1 | `infer_types`, as now. It writes the types into the tree. |
| 2 | One walk, children first. On each node, run each processor whose check is true, in the order of registration. |

What this goal puts in pass 2:

1. **The rewrites of `rewrite_calls`.** It is a second walk now. Its
   rewrites become processors, so the count stays at 2.
2. **Seven rewrites that move out of the Jasmin writer.** They already
   work and have tests. Each one builds Python syntax and needs no type:
   `match`, `assert`, `print(*items)`, `for a, b in rows`, `a[i] += v`,
   `del d[k]`, and `divmod(a, b)`.
3. **Five small forms that fail today** ([facts](facts.md#measured)):

```python
print(1 < x in items)            # a chain with `in`
print(0, *items)                 # a value before the starred list
print(list(map(add, a, b)))      # map with two lists
print(list(filter(None, items))) # filter with None
from math import pi              # a name from math
```

The context of a processor has only what these users need:
`ctx.new_name` and `ctx.before`. Each later goal adds the part that it
needs, when it needs it.

These goals add more processors, and they need this goal:
`async-with`, `async-suspend`, `closures`, `call-forms`, `text-formats`,
`typed-rewrites`, and `writer-scans`.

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
- Py2APK/compiler_j/passes/statements.py
- Py2APK/compiler_j/passes/sugar.py
- Py2APK/compiler_j/comprehensions.py
- Py2APK/compiler_j/compiler.py
- Py2APK/compiler_j/builtins.py
- Py2APK/compiler_j/places.py
- Py2APK/compiler_j/loops.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/containers.py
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
