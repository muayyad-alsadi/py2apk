# Plan: Support dynamic format spec strings in `format(x, spec)` and f-strings

Read [facts.md](facts.md) first.

## Phase 1 — Tests first

- [ ] Run `sila prime`, `sila recall` for `format spec`, and
      `ripwire . --impact=_parse_format_spec`.
- [ ] Add `tests/idioms/dynamic_format_spec.py` covering
      `format(x, spec_var)` and `f"{x:{spec_var}}"` across `int`,
      `float`, and `str` with alignment, width, precision, sign, and
      invalid-spec `ValueError`. Confirm it fails today.

## Phase 2 — Runtime format-spec helper

- [ ] Add a runtime format-spec parser and formatter in
      `Py2APK/stdlib/py2apk.py` (then run `touch Py2APK/stdlib`).
- [ ] Dispatch dynamic `str` format specs in `Py2APK/compiler_j/types.py`
      and `expr.py` to the runtime helper while keeping literal specs
      unchanged.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md`; run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, full tests, and
      `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila case` or `lesson`, run `sila facts verify`, write
      `goals/dynamic-format-spec/evidence.md` with `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `feat:`, certify, and
      reconcile `sila goals`.
