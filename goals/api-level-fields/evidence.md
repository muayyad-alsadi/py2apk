# Evidence: Check minSdkVersion on field reads and class references

Verdict: PASS

## Implementation Summary

- Phase 1: defined `API_CLASS_MEMBER = "<class>"`, `API_TABLE_VERSION = 2`,
  `api_table_version`, and `JarCatalog.class_since` in `Py2APK/jar_index.py`,
  stamping SQLite `PRAGMA user_version` in `write_api_table` while keeping
  `API_SCHEMA`, `PROJECT_SCHEMA`, and `_copy_api_levels` unchanged. Extended
  `api_levels_from_xml` in `Py2APK/cli_fetch_platform.py` to emit class rows
  for `<class since>` alongside inherited method/field rows, and made
  `fetch_platform` rebuild stale cached `android.api.sqlite` tables from the
  cached platform zip without network access.
- Phase 2: refactored `_reject_newer_api` into `_reject_newer_member` in
  `Py2APK/compiler_j/calls.py` and checked catalog static fields in both
  `_attribute` and `_type_of_attribute` using plain XML field names. Added
  `_reject_newer_class`, `_resolve_type_name_raw`, and `_copy_node_location`
  in `Py2APK/compiler_j/base.py` to reject platform class references above
  `minSdkVersion` on the outermost resolved internal name only, preserving
  source line numbers for string annotations and keeping project-local types,
  absent rows, and non-static catalog field errors unchanged.
- Phase 3: extended `tests/test_jars.py`, `tests/test_cli_compile_calls.py`,
  and `tests/test_cli_compile_command.py` with XML parsing, `class_since`,
  `write_project_database` merging, stale cache rebuild without network,
  table-driven field and class rejection/acceptance, string annotation lines,
  class-before-member precedence, and lowering-`minSdkVersion` recompile
  coverage.
- Phase 4: updated `docs/covered.md`, `docs/not-covered.md`,
  `docs/interals.md`, and `ROADMAP.md` with zero doc drift and zero
  `quality-delta` gating regressions.

## Verification Results

- `just check`: exit 0, `ty check --error-on-warning Py2APK tests` passed.
- `just lint`: exit 0, `ruff check .` passed.
- `python3 -m unittest discover -s tests -v`: 225 tests, OK (verified via
  `sila gate`).
- `ripwire . --quality-delta --legend=compact`: exit 0, `gating="0"`.
- `ripwire . --doc-drift --legend=compact`: exit 0, `drift="0"`, `dated="0"`,
  `clean="57"`.
- `sila facts verify`: exit 0, 59 / 59 blocks verified (100% integrity).
- `sila gate`: exit 0, all checks pass.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "api-level-fields",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "minSdkVersion field class API check", "matches": 5},
    {"query": "API_CLASS_MEMBER", "matches": 1}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_83113e29"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_799e44f70697"
  }
}
```
