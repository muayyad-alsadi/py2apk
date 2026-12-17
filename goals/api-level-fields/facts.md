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
  check. Project fields (`self` fields and project instance fields) emit
  `getfield` from `LocalType.fields`; keep those unchecked. Cover the
  catalog field read paths and any Java instance-field path present.
- Class-only references are not checked. `_resolve_type_name` in
  `Py2APK/compiler_j/base.py` resolves imported type names and dotted
  modules; `_annotation` calls it for field/parameter/return types, `cast`
  checks use it, and class references can appear without any member invoke.
- Platform API rows come from `Py2APK/cli_fetch_platform.py`
  `api_levels_from_xml`, which parses `<class>`, `<method>`, and `<field>`
  entries from `android-<api>/data/api-versions.xml`. It currently emits
  only method and field rows (`(owner, member, since)`), ignoring the
  `<class since=...>` value. Field rows use the XML field name; method rows
  use `name + descriptor`.
- `Py2APK/jar_index.py` stores `api_levels` rows in `android.api.sqlite`
  and project `jars.db`; `JarCatalog.api_since` returns `MIN(since)` for
  `(owner, member)`. `fetch_platform` skips rebuilding
  `android.api.sqlite` when the file already exists, so schema/data changes
  must detect an old cache table lacking new class rows and rebuild it
  (compare existing migration checks in `index_jar`).
- `Py2APK/compiler_j/module.py` and `calls.py` enforce API checks when
  `self.min_api` is set; `py2apk compile` passes `minSdkVersion` from
  `apktool.yml`, and `ensure_stdlib_jasmin` compiles with the check off.
  Existing tests in `tests/test_cli_compile_command.py` use a temporary
  `jars.db` with `API_SCHEMA` and one `api_levels` row; `tests/test_jars.py`
  covers API table parsing/copying.
- `docs/not-covered.md` "API levels not checked" still lists field reads
  (`getstatic`/`getfield`) and class-only references, plus extension SDK
  levels, deprecated/removed diagnostics, separate `compileSdkVersion`, and
  `py2apk check`/`ty` integration.

## Design constraints and invariants

- Preserve the existing invoke check and error style. New field and class
  errors must name the dotted owner/member or class, required API level,
  configured `minSdkVersion`, and source line. Project-local classes and
  absent API rows are never rejected.
- Store class introduction levels in the platform API table. Either add a
  distinct class-row representation in `api_levels` (e.g., a reserved member
  key used only by a new `JarCatalog` query) or add a parallel schema table;
  keep backward compatibility with existing readers and update
  `API_SCHEMA`/`PROJECT_SCHEMA`, `write_api_table`, `_copy_api_levels`, and
  `test_jars.py`. Prefer an explicit class-level query method on
  `JarCatalog` and keep `api_since(owner, member)` behavior for
  methods/fields.
- Update `api_levels_from_xml` to emit class rows from `<class since>` and
  field/method rows as today. Check platform XML edge cases (missing `since`
  on class/member -> inherit class `since`? existing code uses
  `child.get("since", class_since)` for members; class without since stays
  absent). Preserve existing tests and add class-row coverage.
- Existing cached `android.api.sqlite` files may lack class rows; make
  `fetch_platform` rewrite the API table when class rows/schema are absent,
  without re-downloading the platform archive when it is cached. Use a
  schema marker or probe query rather than adding a new dependency.
- Field check: before emitting a catalog `getstatic`/`getfield`, query
  `api_since(owner, field_name)` (or descriptor-qualified if platform XML
  uses that; verify with real API XML) and reject when `since >
  minSdkVersion`. Do not check project `LocalType.fields` / static constants.
  Cover static platform fields used by generated code paths (e.g.,
  `Gravity.CENTER_VERTICAL`, encoding actions) and reject outdated APIs.
- Class-only check: when resolving a platform class reference with the
  compilation `min_api` set, query the class API level and reject when
  newer than `minSdkVersion`. Avoid duplicate or misleading errors: if a
  member invoke is also too new and the class itself is too new, choose one
  deterministic error (class error or member error) and document/test it.
  Do not reject imports themselves unless a compilation reference resolves
  the type; project classes and stdlib helpers keep current behavior.
- Out of scope for this goal: extension SDK levels (`<sdk id=...>`),
  `deprecated`/`removed` diagnostics, separate `compileSdkVersion`, and
  `py2apk check`/`ty` integration. Leave those in docs/not-covered.md.
- Table-driven tests and JVM compile tests; ensure lowering `minSdkVersion`
  still invalidates incremental compile via `apktool.yml` mtime (existing
  behavior).

## Proof and rejection paths

- Extend `tests/test_jars.py` for XML parsing of class/method/field rows,
  API database rebuild of old cache missing class rows, and catalog
  class-level lookup alongside `api_since`.
- Extend `tests/test_cli_compile_command.py` with a project whose fake
  `jars.db` has a field row and class row: compile rejects field read and
  class-only reference above minSdkVersion, accepts at/above, accepts
  project classes and classes absent from table, and keeps existing invoke
  tests passing.
- Add rejection test for malformed/old API table if applicable; verify
  errors contain source line and minSdkVersion.
- Update docs/covered.md minSdk section, docs/not-covered.md remaining API
  gaps, docs/interals.md API table description, and ROADMAP.md "Not done".
