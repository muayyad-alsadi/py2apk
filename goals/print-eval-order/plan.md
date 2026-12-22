# Plan: Evaluate all `print()` arguments before printing

Read [facts.md](facts.md) first.

## Phase 1 — Reproduce and test

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `print` evaluation order and `System.out`.
- [ ] Add `tests/idioms/print_eval_order.py` testing `print(1, f(2))`,
      multiple side-effecting args (`print(f(1), f(2), f(3))`),
      side-effecting `sep=` / `end=`, and an argument that raises before
      printing. Verify it fails against CPython now.

## Phase 2 — Fix evaluation order

- [ ] Inspect `Py2APK/compiler_j/places.py` (and `passes/` if
      `ast-passes` has landed) with `ripwire . --impact=` before editing.
- [ ] Evaluate all `print()` arguments (and `sep`/`end`) left to right
      into temporaries before emitting any output to `System.out`.

## Phase 3 — Verification and closure

- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record a `sila lesson`, run `sila facts verify`, write
      `goals/print-eval-order/evidence.md` with `Verdict: PASS`, and
      run `sila handoff`.
- [ ] Run `sila gate`, commit with `(goals/print-eval-order/goal.md)`
      under `fix:`, certify via `sila goals certify`, and reconcile
      `sila goals`.
