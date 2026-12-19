# Evidence: Check minSdkVersion on field reads and class references

Verdict: PASS

## Implementation Summary

- Phase 1: defined `API_CLASS_MEMBER = "<class>"`, `API_TABLE_VERSION` as 2,
  `api_table_version`, and `JarCatalog.class_since` in `Py2APK/jar_index.py`,
  stamping SQLite `PRAGMA user_version` in `write_api_table` while keeping
  `API_SCHEMA`, `PROJECT_SCHEMA`, and the copy into `jars.db` unchanged. Extended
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
- `python3 -m unittest discover -s tests -v`: 230 tests, exit 0, OK.
- `api_table_version` reads a corrupt cache file as 0, so `fetch_platform` rebuilds it. A locked file, or one that cannot be opened, raises `sqlite3.OperationalError`.
- Review round 3, `api_table_version`: it takes a keyword-only
  `timeout: float = 5.0`, passed to `sqlite3.connect`. The default matches
  sqlite's own busy timeout, so no caller changes. The test
  `ApiTableVersionTests.test_table_locked_by_another_connection_raises` holds
  `BEGIN EXCLUSIVE` on a second connection and sets `timeout=0.01`. It
  asserts `sqlite3.OperationalError`. Run: `python3 -m unittest
  tests.test_jars.ApiTableVersionTests` (4 tests, OK).
- Review round 3, `_compile_java`: its six parameters are down to four. The
  optional `api_levels`, `min_api`, and `fields` are grouped in the frozen
  dataclass `_CatalogExtras` in `tests/test_cli_compile_calls.py`. Every
  caller passes `extras=_CatalogExtras(...)`. Test behaviour is unchanged.
  Run: `python3 -m unittest discover -s tests -p test_cli_compile_calls.py
  -k MinApi -k KeywordCall` (16 tests, OK).
- `just lint`: exit 0 after the review-round-3 edits. `just check`: exit 0.
- `ripwire . --quality-delta --legend=compact`: after the review-round-3
  edits, `gating="1"`. The one gating row is `short-horizon-churn` on
  `MinApiFieldAndClassTests`, `churn="self"`. Its `was="0" now="2"` count
  comes from this goal's own commits to that class. It is not a defect and
  is not acknowledged. Duplication rows that the new tests created are fixed.
- `ripwire . --edit-check` on `_reject_newer_class`, `_reject_newer_member`,
  and `api_table_version`: `status="unchanged"`, `incompatible="0"`.
- `ripwire . --doc-drift --legend=compact`: last run exit 0, `drift="0"`.
  No doc changed in the PR14 review round.
- `sila facts verify`: exit 0, 66 / 66 blocks verified (100% integrity).
  Run at 2026-12-18 01:04 +03:00. The earlier run recorded 59 / 59.
  Integrity violations: 0 in both runs. Grounding reports 30 missing files,
  and none of them is in this goal.
- `sila gate`: exit 0, all checks pass (run 2026-12-18, before this
  evidence commit).

## Memory Writes

- Briefing: `sila prime` ran at 2026-12-18T01:04:37+03:00.
- Recall: 2 queries. The first returned 5 matches and the second returned 1.
- Writes: memo `fact_6144d88e` grounded to `Py2APK/compiler_j/base.py` and
  `Py2APK/compiler_j/calls.py`. Lesson `fact_861a1ba8` grounded to
  `Py2APK/jar_index.py` and `tests/test_jars.py`. Case `fact_83113e29` was
  already in the store and returned by both recall queries.
- Facts: `sila facts verify` exit code 0. Violation delta: 0 integrity
  violations before and after (blocks 59 to 66).
- Handoff: `hoff_43f98274196a`.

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
  "memos": [{"id": "fact_6144d88e"}],
  "lessons": [{"id": "fact_861a1ba8"}],
  "cases": [{"id": "fact_83113e29"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_43f98274196a"
  }
}
```
