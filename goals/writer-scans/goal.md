# Goal: Untyped function scans move to pass 2

## Goal Description

Before the Jasmin writer writes a function, it scans the function
several times and keeps the results in its own instance fields:

| Scan | Untyped part (moves to pass 2) | Typed part (stays in writer) |
|---|---|---|
| `_non_final_names` | Locals assigned more than once | None (removed from writer) |
| `_classify_lists` | `_note_list_assignments`, `_note_list_uses`, field list literal marks | `_accepts_list_array` overload check |
| `hints.py` | `_unclear_names` | `_walk_types` type inference |

After this goal, one pass-2 processor (`function_facts`, registered last
on each function) collects all untyped facts of each function into a
frozen dataclass attached to the function node (read via a typed helper
in `passes/facts.py`). Pass 2 visits children first, so the function
body is already in its final form when the processor runs.

The writer makes its Java type decisions from those untyped facts, and
stores the remaining per-body typed state (`mutable_lists`,
`local_hints`) in one per-body state object instead of scattered fields.

What we get:

- **Less save/restore state.** `non_final_locals` and `field_list_ids`
  disappear from the writer, and the remaining per-body typed state
  lives in one object (fixing a missing `local_hints` save/restore in
  `async_await.py`). A new kind of function body cannot forget one
  field.
- **Inspectable facts.** A small test helper prints the attached facts
  of each function node.
- **One place for untyped walks.**
- **Five real scan bugs fixed** (in a separate final `fix:` phase, after
  the zero-diff refactor passes): lists created in `try`/`with` then
  mutated with `append`, plus `append`, `items = []`, and
  `x = None; x = "a"` inside `@contextmanager` bodies.

Note on ordering with `closures` (#27): `closures` adds synthetic
top-level functions via `ctx.add_top_level` after the walk, so whichever
goal lands second must ensure those synthetic functions also receive
facts.

Both prerequisites (`ast-passes` and `generator-try-except`) are already
implemented.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: ast-passes, generator-try-except
- **Sequence**: 31
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- justfile
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/facts.py
- Py2APK/compiler_j/lambdas.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/hints.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/containers.py
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/generators.py
- tests/test_ast_passes.py
- tests/test_writer_scans.py
- tests/idioms/
- docs/ast-passes.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/writer-scans/facts.md`](facts.md)
- **Execution Plan**: [`goals/writer-scans/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/writer-scans/goal.md)` or `[goal: writer-scans]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/writer-scans/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, `unverified_count: 0` for delivered goals, with a clean `git status`.
