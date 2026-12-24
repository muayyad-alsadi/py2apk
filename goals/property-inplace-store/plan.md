# Plan: Store back `@property` values on in-place augmented assignment

Read [facts.md](facts.md) first.

## Phase 1 — Tests first

- [ ] Run `sila prime`, `sila recall` for `property setter`, and
      `ripwire . --impact=_place_augmented_assign --legend=compact`.
- [ ] Add `tests/idioms/property_inplace.py` covering `@property` with setter
      (including a copy-returning getter) for set `|=`, dict `|=`, and list
      `+=`.
- [ ] Add rejection tests in `tests/test_cli_compile_collections.py` for
      read-only `@property` targets on `|=` and `+=`.

## Phase 2 — Emit property setter store-back

- [ ] Detect `@property` targets in `_place_augmented_assign`
      (`Py2APK/compiler_j/module.py:497`) and `Py2APK/compiler_j/places.py`,
      reject read-only properties, and store the mutated container back through
      the setter while evaluating the receiver once.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md`; run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila lesson`, run `sila facts verify`, write `evidence.md`
      with `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under `fix:`,
      certify via `sila goals certify`, and reconcile `sila goals`.
