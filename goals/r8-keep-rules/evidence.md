# Evidence: Generate R8 keep rules from the Android manifest

Verdict: PASS

## Implementation Summary

- Phase 1: added `Py2APK/r8_rules.py` with `manifest_component_classes` and
  `write_r8_config`. Parses `AndroidManifest.xml` with
  `defusedxml.ElementTree`, requires a `<manifest>` root, reads attributes
  by the Android XML namespace URI `{http://schemas.android.com/apk/res/android}`,
  collects `<application>` reflection attributes (`android:name`,
  `android:backupAgent`, `android:appComponentFactory`,
  `android:manageSpaceActivity`), direct `<activity>`/`<service>`/`<receiver>`/
  `<provider>` `android:name` values, and direct `<activity-alias>`
  `android:targetActivity` values only. Resolves package-relative,
  unqualified, and fully qualified class names, requires a valid package only
  for relative or unqualified names, allows Java keyword packages (`new`),
  validates ASCII Java binary names (`[A-Za-z_$][A-Za-z0-9_$]*`), and raises
  `ValueError` with manifest path, element, attribute, and raw value on
  invalid inputs. Renders sorted unique `-keep class <name> { *; }` rules,
  appends root `proguard-rules.pro` verbatim if present, writes via a
  temporary file in `.py2apk/` with atomic replace, and skips rewriting when
  bytes match.
- Phase 2: added table-driven, override, writer, idempotency, and rejection
  tests in `tests/test_r8_rules.py`.
- Phase 3: left `Py2APK/cli_build.py` unchanged and added a brief
  `## R8 keep rules` note to `docs/interals.md`.

## Verification Results

- `python3 -m unittest tests.test_r8_rules -v`: 16 tests, OK.
- `just check`: exit 0, `ty check --error-on-warning Py2APK tests` passed.
- `just lint`: exit 0, `ruff check .` passed.
- `python3 -m unittest discover -s tests -v`: 238 tests, OK.
- `ripwire . --quality-delta --legend=compact`: exit 0, `gating="0"`,
  `preexisting-worse="0"`, `verdict v="pass"`.
- `ripwire . --doc-drift --legend=compact`: exit 0, `drift="0"`, `clean="57"`.
- `sila facts verify`: exit 0, ledger intact, 60/60 blocks verified.
- Review fixes (commit "reject symlinks, bound reads"): symlinked
  `AndroidManifest.xml`, `proguard-rules.pro`, `.py2apk`, and `.py2apk/r8.pro`
  raise `ValueError`. Manifest and override reads stop at `MAX_INPUT_BYTES`
  (1 MiB). An unsupported XML encoding raises `ValueError`. An existing `r8.pro`
  that differs, even a larger one, is replaced.

## Memory Writes

Recorded on 2026-12-18 (+03:00) from the worktree of this branch.

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "r8-keep-rules",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "R8 keep rules AndroidManifest", "matches": 5}
  ],
  "memos": [],
  "lessons": [
    {"id": "fact_1d8cf3e3"}
  ],
  "cases": [{"id": "fact_35138391"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_aeaad9896150"
  }
}
```

The schema allows no extra fields, so the details are here:

- `sila prime` briefing: 2026-12-18T00:23:34+03:00. Its inbound handoff was
  stale (27 h old, 24 h limit).
- Lesson `fact_1d8cf3e3` is grounded to `Py2APK/r8_rules.py`.
- `sila facts verify`: exit 0, 60/60 blocks verified. Missing files on
  disk: 24 before the lesson, 24 after. Violation delta: 0.

The 24 missing files come from older facts of other goals and temporary
paths. This goal did not add them.
