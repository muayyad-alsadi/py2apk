# Goal: Support cross-module mutable globals

## Goal Description

Support importing and mutating a module-level global variable across
modules (`from other import count` or `other.count = 1`), building on
the boxed module static fields introduced by `pass2-syntax-chores`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: pass2-syntax-chores
- **Sequence**: 54
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/passes/closures.py
- tests/test_ast_passes.py
- tests/test_cli_compile_module.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/cross-module-globals/facts.md`](facts.md)
- **Execution Plan**: [`goals/cross-module-globals/plan.md`](plan.md)

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`).
2. Implementation is committed with `[goal: cross-module-globals]` under `feat:`.
3. Goal is certified with standalone `Verdict: PASS` in `evidence.md`.
4. `sila goals --json` reports `status: "implemented"` and `verification_status: "verified"` with clean `git status`.
