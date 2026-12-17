# Facts: Check minSdkVersion on field reads and class references

## Priority
Top-5 #3. `ROADMAP.md` "Not done" and `docs/not-covered.md` both list
"API availability beyond invokes": field reads and class-only references
still compile even when they are newer than `minSdkVersion`.

## Current state (verified)

- `Py2APK/compiler_j/calls.py` `_reject_newer_api` guards invokes through
  `_find_method` when a call node is present. It checks
  `JarCatalog.api_since(signature.owner, name + signature.descriptor)` and
  reports `{dotted}.{name} requires API {since}, minSdkVersion is
  {min_api}`. It skips local/project signatures and classes absent from the
  API table.
- `Py2APK/compiler_j/calls.py` `_attribute` emits `getstatic` for catalog
  fields after `self.catalog.field(owner, node.attr)` with no API-level
  check. `_type_of_attribute` also calls `self.catalog.field` when it looks
  up a field type. `_attribute` rejects a non-static catalog field as an
  unknown static field; no catalog `getfield` emission path exists. Project
  fields (`self` fields and project instance fields) emit `getfield` from
  `LocalType.fields`; keep those unchecked.
- Class-only references are not checked. `_resolve_type_name` in
  `Py2APK/compiler_j/base.py` resolves imported type names and dotted
  modules. Its callers cover annotations, casts, class bases, exception
  types, and type queries for calls and attributes. A class reference can
  appear without any member invoke. `_resolve_type_name` recurses through
  nested `ast.Attribute` names.
- Platform API rows come from `Py2APK/cli_fetch_platform.py`
  `api_levels_from_xml`, which parses `<class>`, `<method>`, and `<field>`
  entries from `android-<api>/data/api-versions.xml`. It currently emits
  only method and field rows (`(owner, member, since)`), ignoring the
  `<class since=...>` value. Field rows use the plain XML field name.
  Method rows use `name + descriptor`. Member rows inherit `class_since`
  through `child.get("since", class_since)`.
- `Py2APK/jar_index.py` stores `api_levels` rows in `android.api.sqlite`
  and project `jars.db`; `JarCatalog.api_since` returns `MIN(since)` for
  `(owner, member)`. `fetch_platform` skips rebuilding
  `android.api.sqlite` when the file already exists. `write_project_database`
  copies platform rows through `_copy_api_levels`. Existing `jars.db`
  files do not gain new rows until the next `py2apk fetch_jars`.
- `Py2APK/compiler_j/module.py` and `calls.py` enforce API checks when
  `self.min_api` is set; `py2apk compile` passes `minSdkVersion` from
  `apktool.yml`, and `ensure_stdlib_jasmin` compiles with the check off.
  Existing invoke tests live in `tests/test_cli_compile_calls.py`
  (`MinApiTests` and `_compile_java`) and `tests/test_cli_compile_command.py`
  (`_api_project`). Both create `jars.db` with `API_SCHEMA` and raw
  `api_levels` inserts. `tests/test_jars.py` covers XML parsing, copying,
  and cached-zip rebuild. Its rebuild test starts without an existing
  `android.api.sqlite`, so it does not yet prove that a stale existing
  cache is replaced.
- `docs/not-covered.md` "API levels not checked" still lists field reads
  (`getstatic`/`getfield`) and class-only references, plus extension SDK
  levels, deprecated/removed diagnostics, separate `compileSdkVersion`, and
  `py2apk check`/`ty` integration.

## Design constraints and invariants

- Preserve the existing invoke check and error style. New field and class
  errors must name the dotted owner/member or class, required API level,
  configured `minSdkVersion`, and source line. Project-local classes and
  absent API rows are never rejected.
- Store class introduction levels as class rows in the existing
  `api_levels` table with a reserved member key such as `<class>`. This
  keeps `API_SCHEMA`, `PROJECT_SCHEMA`, `write_api_table`, and
  `_copy_api_levels` unchanged and keeps `api_since(owner, member)`
  behavior for methods and fields. Add `JarCatalog.class_since(owner)` that
  queries the reserved key. Export the key as a shared constant.
- Update `api_levels_from_xml` to emit `(owner, key, class_since)` for each
  `<class since>` that has a value. Keep method/field rows and their
  `child.get("since", class_since)` inheritance. A class or member without
  `since` stays absent.
- Existing cached `android.api.sqlite` files can contain member rows but no
  class rows. Add an API table version marker (SQLite `PRAGMA
  user_version`) written by `write_api_table`. `fetch_platform` must rewrite
  the table when the marker is missing or old, without downloading the
  platform archive when the zip is cached. No new dependency is needed.
- Existing project `jars.db` files also lack class rows. They gain class
  rows when `py2apk fetch_jars` rewrites the database through
  `write_project_database`. Do not make `compile` query the network. State
  the one-time `py2apk fetch_jars` requirement in the docs and test that
  `write_project_database` copies class rows.
- Field check: query `api_since(owner, field_name)` with the plain XML
  field name. Check both `_attribute` (before `getstatic` emission) and
  `_type_of_attribute` (before it returns the field type), so both lookup
  paths stay consistent. Do not check project `LocalType.fields` or
  project static fields. Keep the current unsupported non-static catalog
  field behavior unchanged.
- Class check: add a helper in `base.py` that tests the resolved platform
  class introduction level when `self.min_api` is set. Run it for the
  outermost resolved internal name, not for intermediate nested-class
  qualifiers. Skip `self.class_internal`, classes in `self.project`, and
  absent rows. Error text is `{dotted} requires API {since}, minSdkVersion
  is {min_api}`. Preserve the reference node's source line, including
  string/forward-reference annotations parsed from string constants.
- Error precedence: type resolution happens before member lookup. When a
  class and an invoked member are both newer than `minSdkVersion`, the
  class error wins at the first type reference (for example a parameter
  annotation or a call owner). Existing invoke tests that have member rows
  but no class rows keep their member errors. Document and test this
  deterministic rule.
- Out of scope for this goal: extension SDK levels (`<sdk id=...>`),
  `deprecated`/`removed` diagnostics, separate `compileSdkVersion`, and
  `py2apk check`/`ty` integration. Leave those in docs/not-covered.md.
- Use table-driven tests and compile tests. Ensure lowering `minSdkVersion`
  still invalidates incremental compile via `apktool.yml` mtime (existing
  behavior). `ensure_stdlib_jasmin` compiles with the checks off.

## Proof and rejection paths

- Extend `tests/test_jars.py` for XML parsing of class/method/field rows,
  `class_since`, class-row copying through `write_project_database`, and a
  stale cached `android.api.sqlite` that has member rows but no class rows.
  Assert the stale cache is rebuilt from the cached zip without network
  access and gets the current marker.
- Extend `tests/test_cli_compile_calls.py` `MinApiTests` / `_compile_java`
  with class and field rows: reject field reads and class-only
  annotation/cast/base/reference above `minSdkVersion`, accept at/above,
  accept project-local names and absent rows, assert exact error text and
  source line, cover string annotation line location, and assert
  class-before-member precedence. Keep existing invoke tests passing.
- Extend `tests/test_cli_compile_command.py` `_api_project` with a field
  row and a class row. Add command-level rejection tests for field read and
  class-only reference, verify errors contain source line and
  `minSdkVersion`, and add a lowering-`minSdkVersion` recompile case for a
  new check.
- Update `docs/covered.md` minSdk section, `docs/not-covered.md` remaining
  API gaps, `docs/interals.md` API table description, and `ROADMAP.md`
  "Not done".

## Git Pin Points
- goal claimed: `35e776e`
- goal first verification passed: `0a61d69`
- goal last verification passed: `ba834eb`
