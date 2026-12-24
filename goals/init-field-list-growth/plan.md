# Plan: Detect list field growth in `__init__` and through local aliases

Read [facts.md](facts.md) first.

## Phase 1 — Reproduce and baseline

- [ ] Run `sila prime`, `sila recall` for `grown fields` and `ArrayList`, and
      `ripwire . --for="grown fields classify lists" --legend=compact`.
- [ ] Add `tests/idioms/init_field_list_growth.py` covering
      `self.items: list[int] = [1]` grown via `append`/`+=` and
      `b = t.items; b.append(2)`. Confirm failure today.

## Phase 2 — Fix field growth analysis

- [ ] Fix annotated `__init__` list field handling and local-alias growth
      propagation in `Py2APK/compiler_j/collections.py`,
      `Py2APK/compiler_j/hints.py`, and `Py2APK/compiler_j/passes/facts.py`.
- [ ] Verify output matches CPython and existing list tests stay green.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md`; run `ripwire . --doc-drift --legend=compact`
      until `drift="0"`.
- [ ] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila lesson`, run `sila facts verify`, write `evidence.md`
      with `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under `fix:`,
      certify via `sila goals certify`, and reconcile `sila goals`.
