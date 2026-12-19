# Plan: Check minSdkVersion on field reads and class references

Design is fixed in [`facts.md`](facts.md). This is a top-5 priority goal.
Class introduction levels use a reserved `api_levels` member key, and
cached Android API tables use a SQLite `user_version` marker.

## Phase 1 — Platform API table and catalog queries

- [x] Run `sila prime` and `sila recall "minSdkVersion field class API check"`.
      Claim the goal. Run `ripwire . --impact=SYM --legend=compact` for
      each function to edit.
- [x] In `Py2APK/jar_index.py`, define the shared class-row key (for
      example `<class>`) and a shared API table version constant. Keep `API_SCHEMA`,
      `PROJECT_SCHEMA`, `write_api_table` row shape, and the copy into `jars.db`
      unchanged. Set the SQLite `user_version` marker in
      `write_api_table`. Add `JarCatalog.class_since(owner)` that calls
      `api_since(owner, key)` and keep `api_since(owner, member)` behavior
      for methods and fields.
- [x] Extend `Py2APK/cli_fetch_platform.py` `api_levels_from_xml` to emit
      one class row `(owner, key, class_since)` for each `<class since>`
      and keep existing method/field rows with
      `child.get("since", class_since)` inheritance. Keep classes or
      members without `since` absent.
- [x] Make `fetch_platform` rebuild `android.api.sqlite` when its
      `user_version` marker is not current (for example an old cache with
      no class rows). Reuse the cached platform zip and do not query the
      repository index.
- [x] Update `tests/test_jars.py`: assert class and member parsing,
      `class_since`, and class-row merging through
      `write_project_database`. Change the cached-zip rebuild test to
      start with an old API database that has member rows and no class
      rows, then assert the table is rewritten without network access and
      gets the current marker.

## Phase 2 — Compiler checks

- [x] Refactor `_reject_newer_api` in `Py2APK/compiler_j/calls.py` into a
      shared member API helper or add a parallel helper. Keep the existing
      member error text and call line behavior.
- [x] In `Py2APK/compiler_j/calls.py`, check catalog fields before
      `getstatic` emission in `_attribute` and before returning a field
      type in `_type_of_attribute`. Query `api_since(owner, field_name)`
      with the plain XML field name. Skip project/local fields and absent
      rows. Keep the current unsupported non-static catalog field behavior
      unchanged.
- [x] In `Py2APK/compiler_j/base.py`, add a class API check for resolved
      platform class references when `self.min_api` is set. Check only the
      outermost resolved internal name, not intermediate nested-class
      qualifiers. Skip the current class, project classes, and absent rows.
      Error text is `{dotted} requires API {since}, minSdkVersion is
      {min_api}` with the reference node's line.
- [x] Preserve the source line for string and forward-reference
      annotations when a parsed annotation node loses its location.
- [x] Implement and test error precedence: the class error wins when both
      the class and an invoked member are newer than `minSdkVersion`,
      because type resolution runs first. Existing invoke tests without
      class rows keep their member errors. Respect
      `ensure_stdlib_jasmin` check-off behavior and existing
      `apktool.yml` mtime invalidation.

## Phase 3 — Proof in compiler tests

- [x] Extend `tests/test_cli_compile_calls.py` `MinApiTests` /
      `_compile_java` with class and field rows. Add table-driven tests for
      field read rejection/non-rejection and class-only
      annotation/cast/base/reference rejection/non-rejection. Assert source
      line, owner/member or class text, required API, and
      `minSdkVersion`.
- [x] Add unit tests for project-local names, absent rows, non-static
      catalog field behavior unchanged, class-before-member precedence,
      string annotation line location, and existing invoke checks
      unchanged.
- [x] Extend `tests/test_cli_compile_command.py` `_api_project` with a
      field row and a class row. Add command-level rejection tests for
      field read and class-only reference, and a lowering-`minSdkVersion`
      recompile test for one new error path.
- [x] Run
      `python3 -m unittest tests.test_cli_compile_calls tests.test_cli_compile_command tests.test_jars -v`,
      `just check`, `just lint`, and the full unit suite.

## Phase 4 — Documentation and closeout

- [x] Update `docs/covered.md`, `docs/not-covered.md`, `docs/interals.md`,
      and `ROADMAP.md`: move catalog static field reads and class-only
      references out of unchecked API gaps; describe the class-row key and
      cache rebuild marker; note that old project `jars.db` files gain
      class rows after `py2apk fetch_jars`; keep extension SDK,
      deprecated/removed, `compileSdkVersion`, and `py2apk check`/`ty`
      listed.
- [x] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [x] Run `sila facts verify`, write `goals/api-level-fields/evidence.md`
      with a standalone `Verdict: PASS` line and `## Memory Writes`,
      commit with `[goal: api-level-fields]`, certify, run `sila goals`,
      and run `sila handoff`.
