# Goal: Fix runtime None slice bounds (a[:n] where n is int | None)

## Goal Description

Fix the runtime crash when a slice bound expression has type
`int | None` (boxed `Integer`) and holds `None` at runtime (for example,
`n: int | None = None; xs[:n]`).

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: pass2-syntax-chores
- **Sequence**: 53
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/expr.py
- Py2APK/stdlib/py2apk.py
- tests/idioms/optional_slice_bounds.py
- tests/test_cli_compile_collections.py
- docs/covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/optional-slice-bounds/facts.md`](facts.md)
- **Execution Plan**: [`goals/optional-slice-bounds/plan.md`](plan.md)

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`).
2. Implementation is committed with `[goal: optional-slice-bounds]` under `fix:`.
3. Goal is certified with standalone `Verdict: PASS` in `evidence.md`.
4. `sila goals --json` reports `status: "implemented"` and `verification_status: "verified"` with clean `git status`.
