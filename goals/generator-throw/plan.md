# Plan: Support `gen.throw(exc)` on generators

Read [facts.md](facts.md) first.

## Phase 1 — Tests first

- [ ] Run `sila prime`, `sila recall` for `generator-close`, and
      `ripwire . --for="generator close inject" --legend=compact`.
- [ ] Add `tests/idioms/generator_throw.py` covering caught `throw()` yielding
      a value, uncaught `throw()` propagating, `throw()` hitting `finally`,
      and `throw()` on fresh/exhausted generators.

## Phase 2 — Implement `gen.throw(exc)`

- [ ] Emit `throw` support on generator classes in
      `Py2APK/compiler_j/generators.py` and wire call dispatch in
      `Py2APK/compiler_j/calls.py`.
- [ ] Verify `-Xverify:all` passes and output matches CPython.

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
