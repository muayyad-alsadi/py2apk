# Plan: Warn at compile time when a conditionally born local may be unassigned

Read [facts.md](facts.md) first.

## Phase 1 — Tests first

- [ ] Run `sila prime`, `sila recall` for `UnboundLocalError`, and
      `ripwire . --for="conditionally born local" --legend=compact`.
- [ ] Add unit tests in `tests/test_try_exits.py` verifying a warning is
      emitted for a read of a maybe-unassigned local and not emitted when all
      branches assign it.

## Phase 2 — Add definite-assignment check

- [ ] Add lightweight definite-assignment tracking in
      `Py2APK/compiler_j/passes/facts.py` and emit the compile warning from
      `Py2APK/compiler_j/module.py`.

## Phase 3 — Verification and closure

- [ ] Update `docs/not-covered.md`; run `ripwire . --doc-drift --legend=compact`
      until `drift="0"`.
- [ ] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila memo`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under `feat:`,
      certify via `sila goals certify`, and reconcile `sila goals`.
