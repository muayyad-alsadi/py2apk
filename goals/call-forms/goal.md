# Goal: `*args`, `**kwargs`, keyword-only parameters, and other defaults

## Goal Description

These parameter forms do not compile today. Processors of `ast-passes`
write each one as a plain parameter, and change each call to match.

```python
def total(*numbers: int) -> int:        # numbers: list[int]
    return sum(numbers)

total(1, 2, 3)                          # total([1, 2, 3])
```

| Form | What the processor writes |
|---|---|
| `*numbers: int` | `numbers: list[int]`. A call packs its extra arguments in a list. |
| `**options: str` | `options: dict[str, str]`. A call packs its extra keywords in a dict. |
| `*, fast: bool = False` | A plain parameter. Calls already use the keyword. |
| `x: int, /, y: int` | Plain parameters. |
| `b: int = base()` | A module value, made one time at start, as CPython does. A call that leaves out `b` passes it. |
| `f(*items)`, `f(**options)` | When `f` has `*args` or `**kwargs`, the list or the dict goes in as it is. |

One goal, because each form changes a signature and its calls in the
same way. The index of the project must see the new signatures. So this
goal makes `_read_tree` (`Py2APK/compiler_j/indexer.py:112`) run pass 2,
and adds `ctx.project` to the context of `ast-passes`.

**This also opens the standard library.** Many pure Python modules use
`*args`. Today only the modules without it compile.

This goal needs `ast-passes`. Note: `closures` (#27) also edits `Ctx`,
so do not run `call-forms` and `closures` in parallel; whichever lands
second must test both together.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: ast-passes
- **Sequence**: 28
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/call_forms.py
- Py2APK/compiler_j/indexer.py
- tests/test_ast_passes.py
- tests/idioms/call_forms.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/call-forms/facts.md`](facts.md)
- **Execution Plan**: [`goals/call-forms/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/call-forms/goal.md)` or `[goal: call-forms]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/call-forms/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
