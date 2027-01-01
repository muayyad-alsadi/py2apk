# Plan: Support lambda *args/**kwargs, keyword calls, and multi-arity Callable values

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests

- [ ] Claim the goal lock, run `sila prime` and `sila recall`, and take
      a `PYTHONHASHSEED=0 just jasmin-snapshot`.
- [ ] Add `tests/idioms/callable_signatures.py` covering `lambda *args`,
      `lambda **kwargs`, keyword calls on function values, and escaping
      multi-arity defaulted callables; update
      `tests/test_function_defaults.py:300`.

## Phase 2 — Implementation

- [ ] Design and emit varargs/kwargs/multi-arity dispatch on
      `py2apk$fn$` in `Py2APK/compiler_j/lambdas.py`, `calls.py`,
      `types.py`, and `passes/closures.py`, keeping existing fixed-arity
      lambdas fast.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff`, update `docs/covered.md` and
      `docs/not-covered.md`, run `just check`, `just lint`, targeted
      `just test` (`test_function_defaults.py`,
      `test_cli_compile_lambda.py`, `test_pythonic_types.py`), and
      close via Sila.
