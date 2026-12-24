# Plan: No silent wrong answer when an int is too large

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [ ] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [ ] Add rejection tests for a literal above 64 bits, also as a default, in
      a class field, and with a minus. `-9223372036854775808` is valid.
- [ ] Add `tests/idioms/int_range.py`: `long` defaults, the hash loop of
      facts, and `OverflowError` from `+`, `-`, `*`, `**`, `<<`, `+=`, and
      `abs`, caught by the program. CPython does not raise here, so put these
      cases in `tests/test_number_widening.py`.
- [ ] Measure a loop of 100 million additions, and one with array indexes,
      with `iadd` and with `addExact`, on the JVM, and on Android if a device
      starts.

## Phase 2 — Implementation

- [ ] Give a compile error for a literal that does not fit in 64 bits.
- [ ] Support `long` defaults.
- [ ] If the exact methods cost less than 10%, use them for `int` and `long`,
      and raise `OverflowError` with a text that says to write `long`. Do not
      use them for a loop counter that the compiler knows is in range. If
      they cost more, add an option of `py2apk compile` that turns them on,
      and write the numbers in `docs/not-covered.md`.
- [ ] Compute an expression with a constant mask in `long`.

## Phase 3 — Verification and closure

- [ ] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_arithmetic.py tests/test_number_widening.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `feat:`, certify, and reconcile `sila goals`.
