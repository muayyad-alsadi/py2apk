# Plan: Support runtime `object | object` merge dispatch in `py2apk.operate`

Read [facts.md](facts.md) first.

## Phase 1 — Tests first

- [ ] Run `sila prime`, `sila recall` for `operate`, and
      `ripwire . --impact=_container_binop --legend=compact`.
- [ ] Add `tests/idioms/object_merge.py` covering `object | object` on dicts
      and sets (including values from `json.loads`).

## Phase 2 — Implement runtime dispatch

- [ ] Add `Map` and `Set` union handling to runtime operator dispatch in
      `Py2APK/stdlib/py2apk.py` (then `touch Py2APK/stdlib`) and wire
      `object | object` in `Py2APK/compiler_j/containers.py`.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md`; run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila memo`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under `feat:`,
      certify via `sila goals certify`, and reconcile `sila goals`.
