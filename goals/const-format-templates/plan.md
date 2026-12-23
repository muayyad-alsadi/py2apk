# Plan: Support module-constant format templates (`FMT.format(...)` and `FMT % x`)

Read [facts.md](facts.md) first. Start when `text-formats` is done.

## Phase 1 — Tests first

- [ ] Run `sila prime`, `sila recall` for `module constant` and
      `text_formats`, and `ripwire . --impact=infer_types`.
- [ ] Add `tests/idioms/const_format_templates.py` covering module
      constant `FMT.format(...)`, `FMT.format_map(...)`, `FMT % x`, and
      a negative test where a local parameter shadows `FMT`.

## Phase 2 — Constant template resolution

- [ ] Collect immutable module-level `str` constants in Pass 1
      (`Py2APK/compiler_j/infer.py`) into `Ctx` (excluding `global`
      names).
- [ ] Resolve unshadowed constant names in
      `Py2APK/compiler_j/passes/text_formats.py` before running the
      literal-template lowerings.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md`; run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, full tests, and
      `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila lesson` or `memo`, run `sila facts verify`, write
      `goals/const-format-templates/evidence.md` with `Verdict: PASS`,
      run `sila handoff`, `sila gate`, commit under `feat:`, certify,
      and reconcile `sila goals`.
