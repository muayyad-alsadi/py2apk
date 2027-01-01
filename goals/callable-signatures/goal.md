# Goal: Support lambda *args/**kwargs, keyword calls, and multi-arity Callable values

## Goal Description

Extend first-class function values (`py2apk$fn$`) to support `lambda
*args, **kwargs`, keyword calls on function values (`fn(b=2, a=1)`),
`Callable[..., R]`, and escaping defaulted lambdas called at multiple
arities.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: pass2-syntax-chores
- **Sequence**: 55
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/lambdas.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/passes/closures.py
- tests/idioms/callable_signatures.py
- tests/test_function_defaults.py
- tests/test_cli_compile_lambda.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/callable-signatures/facts.md`](facts.md)
- **Execution Plan**: [`goals/callable-signatures/plan.md`](plan.md)

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`).
2. Implementation is committed with `[goal: callable-signatures]` under `feat:`.
3. Goal is certified with standalone `Verdict: PASS` in `evidence.md`.
4. `sila goals --json` reports `status: "implemented"` and `verification_status: "verified"` with clean `git status`.
