# Goal: Support unannotated empty dict merge and custom __or__/__ior__ operators

## Goal Description

Support unannotated empty dict merge (`a = {}; a |= {...}`) via
alias-safe type inference and support custom `__or__` / `__ior__`
dunder operators on user classes.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: pass2-syntax-chores
- **Sequence**: 57
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/expr.py
- tests/idioms/dict_operator_protocol.py
- tests/test_cli_compile_collections.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/dict-operator-protocol/facts.md`](facts.md)
- **Execution Plan**: [`goals/dict-operator-protocol/plan.md`](plan.md)

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`).
2. Implementation is committed with `[goal: dict-operator-protocol]` under `feat:`.
3. Goal is certified with standalone `Verdict: PASS` in `evidence.md`.
4. `sila goals --json` reports `status: "implemented"` and `verification_status: "verified"` with clean `git status`.
