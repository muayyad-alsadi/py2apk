# Goal: Property setter, in-place set operators, and slice assignment

## Goal Description

These forms either fail to compile today or compile with silent wrong
output. Each one needs the Java type and storage kind of an expression
(is `t` a class with a setter for `v`? Is `a` a `HashSet`? Is `items` an
`ArrayList` or a fixed Java array?):

| Form | What it does |
|---|---|
| `t.v = 5`, `self.v = 5`, `t.v += 5` with `@v.setter` | Calls the setter method (and rejects assigning to a read-only `@property`) |
| `a ^ b` on sets | New `set_either` helper in `py2apk.py` (`\|`, `&`, `-` already compile) |
| `a \|= b`, `&=`, `-=`, `^=` on sets | Mutates `a` in place on `HashSet` (fixes silent aliasing bug) |
| `sorted(s)` on sets (and dicts) | Converts to list before sorting (`sorted(a \| b)` works) |
| `items[0:2] = [9]` and `del items[0:2]` | Mutates growable lists in place via a helper in `py2apk.py` |
| Set methods (symmetric difference, subset/superset/disjoint, and in-place update methods) | Small helpers in `py2apk.py` and `_SET_METHODS` |

**Where the work goes (resolved before implementation).**
The new forms stay in the Jasmin writer, and the three typed writer
rewrites (`_zip_call`, `_each_value`, `_times_minus_one`) stay in the
writer too. Pass 2 (`lower`) does not receive `project`, `catalog`, or
storage-kind facts; moving `any`/`all` would still leave writer code for
lazy positions (`x and any(...)`) and for `min`/`max`/`async_await`; and
moving `zip` would break Pass 2's `lower_map_multi`. This goal does not
touch `Ctx` or `ctx.before` (`async-suspend` owns `ctx.before`). Record
this departure from the `AGENTS.md` processor `SHOULD` in `evidence.md`.

This goal needs `ast-passes` (already implemented). Note: `writer-scans`
also edits `collections.py`, `module.py`, and `containers.py`, so do not
run both goals in parallel.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: ast-passes
- **Sequence**: 30
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/places.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/containers.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/passes/statements.py
- Py2APK/stdlib/py2apk.py
- tests/idioms/typed_setters.py
- tests/idioms/typed_sets.py
- tests/idioms/typed_slices.py
- tests/test_cli_compile_collections.py
- tests/test_byte_slice.py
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
