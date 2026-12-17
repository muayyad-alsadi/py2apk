# Plan: Generate R8 keep rules from the Android manifest

Design is fixed in [`facts.md`](facts.md). This goal supplies the config
generator used by `r8-jar`.

## Phase 1 — Manifest parser and rule renderer

- [ ] Run `sila prime` and `sila recall "R8 keep rules AndroidManifest"`.
      Claim the goal. Run `ripwire . --impact=SYM --legend=compact` for
      each function to edit.
- [ ] Add `Py2APK/r8_rules.py` with typed manifest component extraction
      using `defusedxml.ElementTree`, package-relative name resolution,
      Java binary name validation, sorted deduplication, and optional
      `proguard-rules.pro` append.
- [ ] Add `write_r8_config(project_root: Path) -> Path` that atomically
      writes `.py2apk/r8.pro` and returns the path. Handle missing/malformed
      manifest and bad component names with clear errors.

## Phase 2 — Proof in `tests/test_r8_rules.py`

- [ ] Add table-driven tests for relative, unqualified, fully qualified,
      duplicate, multi-component, application-name, all component tags,
      activity-alias, and optional override cases.
- [ ] Add rejection tests for malformed XML, missing package with relative
      name, and injection-like names. Add idempotency test.
- [ ] Run `python3 -m unittest tests.test_r8_rules -v`, `just check`,
      `just lint`, and full unit suite.

## Phase 3 — Documentation and closeout

- [ ] Update `docs/interals.md` build layout notes for the R8 config
      scratch file if needed. Confirm no build behavior changed yet.
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/r8-keep-rules/evidence.md`
      with a standalone `Verdict: PASS` line and `## Memory Writes`,
      commit with `[goal: r8-keep-rules]`, certify, run `sila goals`,
      and run `sila handoff`.
