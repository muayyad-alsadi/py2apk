# Goal: Close trivial dataclass, property deleter, Queue[T], gzip, and doc chores

## Goal Description

Close four small class, annotation, and stdlib gaps plus clean up stale
entries in `ROADMAP.md` and `docs/not-covered.md`.

1. **`@dataclass(eq=..., init=..., repr=...)`**: parse boolean `eq`,
   `init`, and `repr` options on `@dataclass(...)` and skip generating
   the matching method when set to `False`.
2. **Property `@<name>.deleter` and `del obj.prop`**: support
   `@<name>.deleter` on classes (mirroring `@<name>.setter` as
   `$del$<name>`) and compile `del obj.prop` to call it.
3. **`asyncio.Queue[T]` subscript type**: accept `asyncio.Queue[T]` in
   annotations (matching how `asyncio.Task[T]` and async iterators are
   parsed) so standard typed queues compile.
4. **`gzip.compress` optional arguments**: add `compresslevel: int = 9`
   and `mtime: int = 0` to `Py2APK/stdlib/gzip.py` using
   `function-defaults`.
5. **Stale doc cleanup**: remove the already-shipped items still listed
   as unsupported in `ROADMAP.md` and `docs/not-covered.md` (`map` multi,
   `filter(None, xs)`, keyword arguments, positional-only `/`,
   `enumerate` as a value, dynamic format specs, `base64`, and
   `async-nio` under `Not done`).

Depends on `call-forms`, `compiler-gaps`, and `pass2-syntax-chores`
(serializes shared edits to `Py2APK/compiler_j/types.py`,
`docs/covered.md`, and `docs/not-covered.md`).

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: call-forms, compiler-gaps, pass2-syntax-chores
- **Sequence**: 50
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/ast_util.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/containers.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/places.py
- Py2APK/compiler_j/types.py
- Py2APK/stdlib/gzip.py
- tests/idioms/class_annotation_chores.py
- tests/test_gzip_decompress.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/class-annotation-chores/facts.md`](facts.md)
- **Execution Plan**: [`goals/class-annotation-chores/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/class-annotation-chores/goal.md)` or `[goal: class-annotation-chores]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/class-annotation-chores/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
