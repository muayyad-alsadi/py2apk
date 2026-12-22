# Plan: Support `math.inf`, `math.nan`, and `float('inf')` / `float('nan')`

Read [facts.md](facts.md) first.

## Phase 1 — Tests first

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `inf`, `nan`, and `Double` literals.
- [ ] Add `tests/idioms/math_special_floats.py` covering `math.inf`,
      `-math.inf`, `math.nan`, `from math import inf, nan`, and
      `float("inf")`, `float("-inf")`, `float("nan")`, including
      comparisons and `print()`. Verify it fails now.

## Phase 2 — Compiler and runtime fixes

- [ ] Emit valid Jasmin bytecode for `math.inf`, `-math.inf`, and
      `math.nan` in `Py2APK/compiler_j/expr.py` (using JVM
      `java/lang/Double` static fields or valid `ldc2_w` encoding).
- [ ] Add `math.inf` and `math.nan` to `_MATH_VALUES` (or
      `passes/calls.py` if `ast-passes` has landed) and to
      `_bind_math_from_import` in `Py2APK/compiler_j/module.py`.
- [ ] Fix `float("inf")`, `float("-inf")`, `float("+inf")`, and
      `float("nan")` (case-insensitive, matching Python) in
      `Py2APK/compiler_j/builtins.py` or helper code.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record a `sila lesson` or `memo`, run `sila facts verify`, write
      `goals/math-special-floats/evidence.md` with `Verdict: PASS`, and
      run `sila handoff`.
- [ ] Run `sila gate`, commit with `(goals/math-special-floats/goal.md)`
      under `feat:`, certify via `sila goals certify`, and reconcile
      `sila goals`.
