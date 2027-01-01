# Goal: Support first-class runtime slice objects and tuple subscripts

## Goal Description

Support storing `slice(...)` objects in variables (`s = slice(1, 5, 2);
xs[s]`, `xs[s] = rhs`, `del xs[s]`, `s.start`, `s.stop`, `s.step`,
`s.indices(n)`) and multi-index tuple subscripts (`a[1, 2]`).

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: pass2-syntax-chores
- **Sequence**: 52
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/expr.py
- Py2APK/stdlib/py2apk.py
- tests/idioms/slice_objects.py
- tests/test_cli_compile_collections.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/slice-objects/facts.md`](facts.md)
- **Execution Plan**: [`goals/slice-objects/plan.md`](plan.md)

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`).
2. Implementation is committed with `[goal: slice-objects]` under `feat:`.
3. Goal is certified with standalone `Verdict: PASS` in `evidence.md`.
4. `sila goals --json` reports `status: "implemented"` and `verification_status: "verified"` with clean `git status`.
