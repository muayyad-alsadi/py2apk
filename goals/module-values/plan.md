# Plan: Support non-literal module-level values and call defaults in clinit

Read [facts.md](facts.md) first.

## Phase 1 — Tests first

- [ ] Run `sila prime`, `sila recall` for `clinit` and module values, and
      `ripwire . --for="module constants clinit" --legend=compact`.
- [ ] Add `tests/idioms/module_values.py` covering module-level call
      initializers (`b: int = base()`), expression initializers, and
      non-literal parameter defaults evaluated once at module load.

## Phase 2 — Emit clinit initializers

- [ ] Support non-literal module-level initializers in `Py2APK/compiler_j/module.py`
      and wire default-value lookup in `Py2APK/compiler_j/types.py` and
      `Py2APK/compiler_j/calls.py`.
- [ ] Verify output matches CPython and `-Xverify:all` passes.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md`; run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila memo` or `case`, run `sila facts verify`, write
      `evidence.md` with `## Memory Writes` (`sila/memory-writes/v1`) and
      standalone `Verdict: PASS`, run `sila handoff`, `sila gate`, commit
      under `feat:`, certify via `sila goals certify`, and reconcile
      `sila goals`.
