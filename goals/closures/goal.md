# Goal: Functions in functions, nonlocal, global, and generator values

## Goal Description

These forms do not compile today. Processors of `ast-passes` move each one
to the top level of the module, where the compiler already works.

```python
def outer(k: int) -> int:
    def inner(a: int) -> int:
        return a * k
    return inner(3)
```

becomes:

```python
def _py2apk_outer_inner(k: int, a: int) -> int:
    return a * k

def outer(k: int) -> int:
    return _py2apk_outer_inner(k, 3)
```

The forms, in one goal, because they use the same two parts: move a
function to the top level, and keep a shared variable in a box.

| Form | What the processor writes |
|---|---|
| A function in a function | A top-level function. The locals it reads become its first parameters. |
| The same function as a value | `lambda a: _py2apk_outer_inner(k, a)`. A lambda can already capture `k`. |
| `nonlocal n` | `n` goes in a box. Both functions read and write the box. |
| A lambda that captures a local that gets a new value | The same box. |
| `global count` | The module name goes in one box for the module. |
| `g = (x * 2 for x in items)` | A top-level generator function. `g` is its call. |
| `e = enumerate(items)` | The same, with `for i, x in enumerate(items): yield i, x`. |

This goal needs `ast-passes`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: ast-passes
- **Sequence**: 27
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/closures.py
- Py2APK/compiler_j/infer.py
- tests/test_ast_passes.py
- tests/idioms/closures.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/closures/facts.md`](facts.md)
- **Execution Plan**: [`goals/closures/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/closures/goal.md)` or `[goal: closures]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/closures/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
