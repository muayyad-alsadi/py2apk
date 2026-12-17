# Plan: Check minSdkVersion on field reads and class references

Design is fixed in [`facts.md`](facts.md). This is a top-5 priority goal.

## Phase 1 — Platform API table and catalog queries

- [ ] Run `sila prime` and `sila recall "minSdkVersion field class API check"`.
      Claim the goal. Run `ripwire . --impact=SYM --legend=compact` for
      each function to edit.
- [ ] Extend `Py2APK/cli_fetch_platform.py` `api_levels_from_xml` to emit
      class introduction rows from `<class since>` (preserving existing
      method/field rows) and add class-row support to
      `Py2APK/jar_index.py` schemas/insert/copy functions.
- [ ] Add a `JarCatalog` class-level API query and keep `api_since` for
      members. Make `fetch_platform` detect cached `android.api.sqlite`
      files lacking class rows and rebuild the table without re-downloading
      the platform archive.
- [ ] Update `tests/test_jars.py` for class/member parsing, cache rebuild,
      and catalog queries.

## Phase 2 — Compiler checks

- [ ] In `Py2APK/compiler_j/calls.py`, add a field API check before catalog
      `getstatic`/`getfield` emission using the field name/descriptor form
      matching API XML. Keep project fields and absent rows allowed; reuse
      error wording/location style.
- [ ] In `Py2APK/compiler_j/base.py` (and call sites as needed), check
      platform class introduction levels when resolving a class reference
      under `min_api`. Keep project/local classes and absent rows allowed;
      keep member invoke checks working and avoid duplicate errors.
- [ ] Respect `ensure_stdlib_jasmin` check-off behavior and existing
      `apktool.yml` mtime invalidation.

## Phase 3 — Proof in `tests/test_cli_compile_command.py`

- [ ] Extend the fake API project helper with a field row and class row.
      Add table-driven tests for field read rejection/non-rejection and
      class-only annotation/cast/reference rejection/non-rejection; assert
      source line, owner/member or class text, required API, and
      `minSdkVersion`.
- [ ] Add tests for project-local names, absent API rows, class+member
      too-new determinism, lowering minSdk triggers recompile/reject, and
      existing invoke checks unchanged.
- [ ] Run `python3 -m unittest tests.test_cli_compile_command tests.test_jars -v`,
      `just check`, `just lint`, and full unit suite.

## Phase 4 — Documentation and closeout

- [ ] Update `docs/covered.md`, `docs/not-covered.md`, `docs/interals.md`,
      and `ROADMAP.md`: move field reads and class-only references out of
      unchecked API gaps; keep extension SDK, deprecated/removed,
      compileSdkVersion, and `py2apk check`/`ty` listed.
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/api-level-fields/evidence.md`
      with a standalone `Verdict: PASS` line and `## Memory Writes`,
      commit with `[goal: api-level-fields]`, certify, run `sila goals`,
      and run `sila handoff`.
