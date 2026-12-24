# Plan: Recompile callers when a callee signature or default changes

Read [facts.md](facts.md) first.

## Phase 1 — Reproduce and baseline

- [ ] Run `sila prime`, `sila recall` for incremental compile and stale callers,
      and `ripwire . --impact=_modified_sources --legend=compact`.
- [ ] Add a multi-module incremental compile test in `tests/test_cli_compile.py`
      where module A calls module B with a default value, then B's default
      changes and compile runs again. Confirm caller A stays stale today.

## Phase 2 — Invalidate dependent callers

- [ ] Track module interface signatures (or reverse imports) in
      `Py2APK/cli_compile.py` so modifying a module's signatures or defaults
      schedules dependent callers for recompilation.
- [ ] Confirm the new multi-module test passes and unchanged incremental
      builds still skip clean files.

## Phase 3 — Verification and closure

- [ ] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila lesson`, run `sila facts verify`, write `evidence.md`
      with `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under `fix:`,
      certify via `sila goals certify`, and reconcile `sila goals`.
