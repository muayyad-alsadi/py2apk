# Plan: Support chained list assignment with mutation (`a = b = [1]; a.append(2)`)

Read [facts.md](facts.md) first.

## Phase 1 — Reproduce and test

- [ ] Run `sila prime` and `sila recall` for `chained assignment` and
      `ArrayList`. Run `ripwire . --impact=_note_list_assignments`.
- [ ] Add `tests/idioms/chained_list_assign.py` covering
      `a = b = [1]; a.append(2); print(a, b)` and `a = b = []; b.append(1)`.
      Confirm it fails today.

## Phase 2 — Classify chained list assignments

- [ ] Teach the list assignment scan (`collections.py` or
      `passes/facts.py` if `writer-scans` has landed) to track
      multi-target chained assignments (`a = b = [...]`) as aliases of
      the same list literal, so mutation through either name promotes
      the shared list to `ArrayList`.
- [ ] Verify the assignment emitter in `Py2APK/compiler_j/module.py`
      evaluates the list literal once and stores the same reference into
      each target.

## Phase 3 — Verification and closure

- [ ] Run `just check`, `just lint`, full tests, and
      `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila lesson`, run `sila facts verify`, write
      `goals/chained-list-assign/evidence.md` with `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `fix:`, certify, and
      reconcile `sila goals`.
