# Plan: Fix boxed numeric equality (`1 == 1.0`), `>2^53` int order, and wide int `pow`

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock, run `sila prime` and `sila recall` for numeric
      equality and `order`, and run `ripwire . --impact=order --format=lines --limit=20`.
- [ ] Run `just jasmin-snapshot` before editing.
- [ ] Add `tests/idioms/object_number_equality.py` covering `1 == 1.0` on
      `object`, `order()` on `long` values above `2**53`, and `2**40`.

## Phase 2 — Fix boxed equality, wide order, and wide int pow

- [ ] Fix boxed numeric equality and `long`-exact `order()` in
      `Py2APK/stdlib/py2apk.py` (then `touch Py2APK/stdlib`) and wire
      `Py2APK/compiler_j/compare.py` and `Py2APK/compiler_j/expr.py` for
      wide integer `**`.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff`, delete `.py2apk/jasmin-baseline.json`, update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_compare.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record `sila lesson`, run
      `sila facts verify`, write `evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`) and standalone `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `fix:`, certify, and
      reconcile `sila goals`.
