# Plan: Mutate lists in place for `a += b` instead of rebinding

Read [facts.md](facts.md) first.

## Phase 1 — Reproduce and baseline

- [ ] Run `sila prime` and `sila recall` for `augmented assign` and
      `list +=`. Run `ripwire . --impact=` for `_augmented_assign`,
      `lower_aug_assign`, and `_classify_lists`.
- [ ] Run `just jasmin-snapshot`.
- [ ] Add `tests/idioms/list_iadd.py` testing `b = a; a += [2]`,
      `a += a`, and `t.items += [2]` with aliases. Confirm it fails
      against CPython today.

## Phase 2 — In-place list `+=`

- [ ] Mark `+=` list targets as grown in `_changed_names` /
      `_classify_lists` (`Py2APK/compiler_j/collections.py`) and
      `_grown_fields`.
- [ ] Lower `a += b` on `ArrayList` to `a.extend(b)` (in-place mutation)
      in `_augmented_assign` (`module.py`) and guard `lower_aug_assign`
      (`passes/statements.py`). Give a clear error when mutating a
      fixed-array parameter in place.

## Phase 3 — Verification and closure

- [ ] Check `just jasmin-diff`, `just check`, `just lint`, full tests,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila lesson`, run `sila facts verify`, write
      `goals/list-iadd-inplace/evidence.md` with `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `fix:`, certify, and
      reconcile `sila goals`.
