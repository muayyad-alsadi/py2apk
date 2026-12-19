# Evidence: Shrink APKs with R8 release build

Verdict: PASS

## Implementation Summary

- `py2apk build` runs `com.android.tools.r8.R8 --release` with the app classes
  and the dependency jars. It passes `.py2apk/r8.pro` and writes
  `.py2apk/r8-mapping.txt`.
- `py2apk build --debug` does not shrink or rename. It reads no keep rules.
- `_package_apk` is split into `_platform_libraries`, `_r8_inputs`,
  `_r8_command`, `_prepare_mapping_path`, `_run_r8`, and `_copy_dex_outputs`.
- `write_r8_config` always adds the custom view rule.
- `fetch_jars` does not dex dependencies.
- `README.md`, `ROADMAP.md`, `docs/interals.md`, and `AGENTS.md` describe R8.

## Differences from the plan

- Debug also passes `--map-diagnostics:MissingDefinitionsDiagnostic error
  warning`. Without it, the `weather` template failed in debug with
  `Missing class javax.lang.model.element.Modifier`.
- `facts.md` said that the R8 command line does not read
  `META-INF/proguard/*.pro` from jars. It does. `--pg-conf-output` listed
  `gson.pro` and `okhttp3.pro`. The docs and `facts.md` are corrected.
- An `apktool.yml` that is not a mapping is now a build error, not a traceback.
- The dex sidecar helpers and their three direct tests are removed after the
  code review of PR #16. The plan kept them for now, but no code used them.

## Verification Results

- `python3 -m unittest discover -s tests`: 294 tests, OK. Before this goal: 282.
  The review fix removed three tests of the deleted helpers.
- The real R8 test ran, it was not skipped. Release keeps the manifest class
  and the layout view and removes the unused class. Debug keeps all three.
- `just check`: exit 0. `just lint`: exit 0.
- `ripwire . --doc-drift --legend=compact`: exit 0, `drift="0"`.
- `ripwire . --quality-delta=cc8576a..HEAD --legend=compact`: exit 0 after the
  review fix, `gating="0"`.
- `sila facts verify`: exit 0, 88 / 88 blocks verified.

Real builds from `py2apk init`, with apktool and signing. Sizes are in bytes:

| Template | Release dex | Debug dex | Release APK | Debug APK |
|---|---|---|---|---|
| weather | 223360 | 2770468 | 119183 | 1012111 |
| kitchensink | 20536 | 36156 | 881430 | 889622 |
| helloworld | 3444 | 3456 | 12687 | 12687 |
| blank | 1624 | 1464 | 8591 | 8591 |

## Open points

- Issue #17: the `chart` template does not compile: `unknown constructor
  com/github/mikephil/charting/data/Entry`. Commit `cc8576a` gives the same
  error, so this goal did not cause it. Its jars pass R8 in both modes.
- No APK was installed on a device.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "r8-jar",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "R8 shrink dex build", "matches": 5}
  ],
  "memos": [],
  "lessons": [{"id": "fact_0929dc31"}, {"id": "fact_8e264c55"}],
  "cases": [{"id": "fact_19812157"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_cfccb47d7381"
  }
}
```

Lesson `fact_8e264c55` corrects the last invariant of case `fact_19812157`.
