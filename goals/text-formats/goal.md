# Goal: `str.format`, `format()`, and more `%` forms, as f-strings

## Goal Description

f-strings compile now, with the full format mini-language. These other
forms do not. Processors of `ast-passes` write each one as an f-string or
as a `%` form that compiles now.

| Form | What the processor writes |
|---|---|
| `"{0:04d} {1}".format(n, s)` | `f"{n:04d} {s}"` |
| `"{name}!".format(name=s)` | `f"{s}!"` |
| `format(x, ".2f")` | `f"{x:.2f}"` |
| `"%(name)s!" % m` | `"%s!" % (m["name"],)` |
| `"%*d" % (w, n)` | an f-string with a nested width, aligned as `%` does |

The template must be a literal. A template in a variable keeps its error.

One goal, because all forms use one small reader of the template and
write the same f-string nodes. Many pure Python modules use
`str.format`.

This goal needs `ast-passes`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: ast-passes
- **Sequence**: 29
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/text_formats.py
- tests/test_ast_passes.py
- tests/idioms/text_formats.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/text-formats/facts.md`](facts.md)
- **Execution Plan**: [`goals/text-formats/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/text-formats/goal.md)` or `[goal: text-formats]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/text-formats/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
