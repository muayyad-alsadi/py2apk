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

becomes (using `$` names from `ctx.new_name`, per Rule 8):

```python
def $outer_inner1(k: int, a: int) -> int:
    return a * k

def outer(k: int) -> int:
    return $outer_inner1(k, 3)
```

The forms, in one goal, because they use the same two parts: move a
function to the top level, and keep a shared variable in a box.

| Form | What the processor writes |
|---|---|
| A function in a function (including recursive, sibling-calling, nested generators, nested `async def`, and inside a method with renamed `self`) | A top-level `$` function. The locals it reads become its first parameters. |
| The same function as a value | Plain function name if no captures; `Callable` annotation + `lambda a: $inner(k, a)` when capturing. |
| `nonlocal n` and mutable captures (including captured lists that mutate with `append` and names assigned once after `def`) | `n` goes in a generated single-field box class (one class per type). Both functions read and write `box.v`. |
| A lambda that captures a reassigned local, parameter, or loop variable | The same single-field box class. |
| `global count` | Pass 1 collects `global` names; Pass 2 lowers all module reads and writes (including functions without `global`) to a 1-item module list. |
| `g = (x * 2 for x in items)`, `for y in (genexpr)`, `return (genexpr)`, genexpr as project-fn arg | A top-level generator function (`-> Iterator[T]`, adding `from collections.abc import Iterator` if missing). Existing fused consumers (`dict`, `sorted`, `join`, `list`, `extend`, `sum`, `any`, `all`, `min`, `max`, `for enumerate`) stay untouched. |
| `e = enumerate(items, start=k)` as a value | A top-level generator function forwarding optional `start`. |

Prerequisites (`ast-passes`, `typed-rewrites`, `writer-scans`) are all
already implemented. Note: `call-forms` (#28) also edits `Ctx` and runs
Pass 2 in the indexer, so do not run `closures` and `call-forms` in
parallel; whichever lands second must test both together.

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
- Py2APK/compiler_j/passes/facts.py
- Py2APK/compiler_j/infer.py
- tests/test_ast_passes.py
- tests/test_python_idioms.py
- tests/test_cli_compile_lambda.py
- tests/test_writer_scans.py
- tests/idioms/closures_genexpr.py
- tests/idioms/closures_nested.py
- tests/idioms/closures_global.py
- docs/ast-passes.md
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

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
