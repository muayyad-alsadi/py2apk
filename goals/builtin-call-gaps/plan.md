# Plan: Support `pow()`, `len(range(...))`, and `default=` in `min` and `max`

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [ ] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [ ] Add `tests/idioms/builtin_call_gaps.py`: the calls above, `pow` with
      `float` and `object`, `pow(3, -1, 7)`, `pow(-3, 3, 5)`, `x: double =
      2 ** n` with `n = -1`, and `min` and `max` with `default=` on a list, a
      generator, and with `key=`. Confirm that it fails.
- [ ] Add rejection tests for `min(1, 2, default=3)` and `len(5)`.

## Phase 2 — Implementation

- [ ] Lower `pow(a, b)` to `a ** b` in a processor. Add `pow_mod`.
- [ ] Add `len` of a range, and `default=` in `min` and `max`.
- [ ] Use `Math.pow` for `int ** int` in a `float` or `double` place.

## Phase 3 — Verification and closure

- [ ] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_arithmetic.py tests/test_cli_compile_collections.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `feat:`, certify, and reconcile `sila goals`.
