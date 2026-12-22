# Plan: Support set comparison operators `<=`, `<`, `>=`, `>`

Read [facts.md](facts.md) first.

## Phase 1 — Tests first

- [ ] Run `sila prime`, `sila recall` for `set comparison`, and
      `ripwire . --for="comparison operators"`.
- [ ] Add `tests/idioms/set_comparisons.py` covering `<=`, `<`, `>=`,
      `>` on equal, proper subset/superset, disjoint, and empty sets.
      Confirm it fails today.

## Phase 2 — Implement set comparisons

- [ ] Add subset/superset helpers in `Py2APK/stdlib/py2apk.py` (then
      `touch Py2APK/stdlib`) and wire `<=`, `<`, `>=`, `>` for
      `_HASH_SET` in `Py2APK/compiler_j/compare.py`.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md`; run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, full tests, and
      `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila memo` or `lesson`, run `sila facts verify`, write
      `goals/set-comparisons/evidence.md` with `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `feat:`, certify, and
      reconcile `sila goals`.
