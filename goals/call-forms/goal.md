# Goal: `*args`, `**kwargs`, keyword-only parameters, and constant defaults

## Goal Description

These parameter forms do not compile today. A small signature normalizer
runs before `infer_types` (in both `_read_tree` and `lower`), and the
call binder in `calls.py` packs `*args` and `**kwargs` using metadata on
`_MethodSignature` (departing from the processor guideline because
method/constructor/inherited calls need receiver types that Pass 2 does
not have; document this departure in `evidence.md`).

```python
def total(*numbers: int) -> int:        # numbers: tuple[int, ...]
    return sum(numbers)

total(1, 2, 3)                          # packs into tuple
```

| Form | How it compiles |
|---|---|
| `*numbers: int` | `tuple[int, ...]` parameter (including empty `total()`). Binder packs extra positional args. |
| `**options: str` | `dict[str, str]` parameter preserving call order. Binder packs extra keywords into a fresh dict. |
| `*, fast: bool = False` and `def f(a=1, *, b)` | Defaults stored by parameter name (not trailing position), so required kwonly after defaults works. |
| `x: int, /, y: int` (and `def f(a, /, **kw)` called as `f(1, a=2)`) | Positional-only enforced by binder; `a=2` routes to `**kw`. |
| `LIMIT`, `60 * 60`, `(1, 2)`, `base()` as defaults | Constant-folded when literal; non-literal module values and call defaults evaluated once in `<clinit>` in source order. |
| `f(1, *items)`, `f(*a, *b)`, `f(**options, k=1)` | Always builds a fresh sequence/dict (`[*items]`, `{**options}`) so callee mutations cannot alias caller's dict. |
| Methods, `__init__`, `@staticmethod`, `async def`, generators, nested `def`, `__aexit__(self, *args)` | All share the normalized signature and binder path. |

Also fixes two closely related compiler gaps:
- Silent keyword evaluation-order bug (`f(b=s(1), a=s(2))` currently
  evaluates `s(2)` before `s(1)` on the JVM) as a standalone `fix:` commit.
- Stale caller bytecode during incremental compile when a callee's
  defaults or `*args`/`**kwargs` signature change (`Py2APK/cli_compile.py`).

Prerequisites `ast-passes` and `closures` are already implemented. Note:
do not run in parallel with `list-param-alias`, which also edits
`calls.py` and `module.py`.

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
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/module.py
- Py2APK/cli_compile.py
- tests/test_ast_passes.py
- tests/test_function_defaults.py
- tests/test_cli_compile_command.py
- tests/idioms/call_forms.py
- docs/ast-passes.md
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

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
- **Workspace artifacts**: delete build and cache output created by this goal (`dist/`, `bin/`, `sila`, `.cache/`, coverage and profile dumps, `*.test`, `.py2apk/jasmin-baseline.json`) before certification; these are gitignored and must not outlive the work.
- **Temp state**: remove goal-specific temp stores, fixtures, worktrees, and home/XDG sandboxes; no wildcard deletes, remove only what this goal created.
- **Verify**: `sila clean --repo --dry-run` reports nothing attributable to this goal, and `git status` stays clean.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/call-forms/goal.md)` or `[goal: call-forms]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/call-forms/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
