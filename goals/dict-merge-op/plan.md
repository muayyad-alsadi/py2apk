# Plan: Support dict merge operators `d1 | d2` and `d1 |= d2`

Read [facts.md](facts.md) first.

## Phase 1 — Tests first

- [ ] Run `sila prime`, `sila recall` for `dict merge`, and
      `ripwire . --impact=_container_binop`.
- [ ] Add `tests/idioms/dict_merge.py` covering `d1 | d2` (overlapping
      and disjoint keys, originals unchanged) and `d1 |= d2` (alias
      visibility, `d1 |= d1`). Confirm it fails today.

## Phase 2 — Implement dict merge

- [ ] Add `dict_merge` helper in `Py2APK/stdlib/py2apk.py` (then
      `touch Py2APK/stdlib`) and wire `ast.BitOr` for dicts in
      `Py2APK/compiler_j/containers.py`.
- [ ] Wire in-place `d1 |= d2` (`putAll`) in
      `Py2APK/compiler_j/module.py` (and guard `lower_aug_assign` for
      attribute/subscript dict targets).

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md`; run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, full tests, and
      `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila memo` or `lesson`, run `sila facts verify`, write
      `goals/dict-merge-op/evidence.md` with `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `feat:`, certify, and
      reconcile `sila goals`.
