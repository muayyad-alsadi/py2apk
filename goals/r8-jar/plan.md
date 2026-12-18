# Plan: Shrink APKs with R8 release build

Design is fixed in [`facts.md`](facts.md). Depends on `r8-keep-rules`.
Keep `Py2APK/r8_rules.py` as shipped; this goal wires it into build.

## Phase 1 — Build integration

- [ ] Run `sila prime` and `sila recall "R8 shrink dex build"`. Claim the
      goal. Run `ripwire . --impact=SYM --legend=compact` for
      `build_project`, `_package_apk`, `_needs_fetch`, and `_run_command`.
- [ ] In `Py2APK/cli_build.py`, update `_needs_fetch` to check recorded
      dependency JAR symlinks and platform JARs with `is_file()`. Drop the
      dependency `.dex` sidecar requirement from build. Keep broken-JAR
      recovery and preserve `fetch_jars` dex-sidecar creation for now.
- [ ] Add one small helper that builds the R8 command. Use
      `com.android.tools.r8.R8` with `--release`, `--dex`,
      `--output .py2apk/dex`, every platform JAR as `--lib`,
      `--min-api <min_sdk(root)>`, `--pg-conf .py2apk/r8.pro`,
      `--pg-map-output .py2apk/r8-mapping.txt`, `--no-data-resources`, app
      `.class` files, and dependency JAR paths from
      `dex_jars(root / "jars.db")`.
- [ ] In `_package_apk`, call `write_r8_config(root)` before R8. Catch
      `ValueError`/`OSError`, print `error: ...`, and return 1 without
      running R8, apktool, or signing. Call `min_sdk(root)` once and report
      `RuntimeError` clearly.
- [ ] Remove any stale `.py2apk/r8-mapping.txt` before R8. Run R8 through
      `_run_command`. Stop on non-zero status. Require
      `.py2apk/dex/classes.dex`, copy it to root `classes.dex`, keep the
      mapping file, then run apktool and signing unchanged.
- [ ] Remove `project_dex_files` use from build. Keep platform JAR
      recovery before R8. Keep Jasmin output, signing, and failure cleanup
      behavior.

## Phase 2 — Tests in `tests/test_cli_build.py`

- [ ] Update fixtures and D8-specific tests to detect
      `com.android.tools.r8.R8`. Rename tests and assertions for R8.
- [ ] Assert the exact R8 command: program inputs are app class files and
      dependency JAR symlinks, with no dependency `.dex` inputs; platform
      JARs are `--lib`; `--min-api` matches `minSdkVersion`; `--pg-conf`
      points to `.py2apk/r8.pro`; `--pg-map-output` points to
      `.py2apk/r8-mapping.txt`; `--release`, `--dex`, and
      `--no-data-resources` are present; `--output` is `.py2apk/dex`.
- [ ] Add tests that build generates `.py2apk/r8.pro` and includes a root
      `proguard-rules.pro` override. Add rejection tests for invalid
      manifest, symlinked override, oversized override, and symlinked
      `.py2apk/r8.pro`; assert build returns 1 before R8 runs.
- [ ] Add tests that a missing dependency `.dex` sidecar does not block
      build when the dependency JAR exists, while a broken dependency JAR
      symlink still triggers `fetch_jars`. Preserve missing platform
      recovery, cold-start platform fetch, missing toolchain, compile
      failure, Jasmin failure, missing output, and signing tests.
- [ ] Add tests for stale mapping removal, R8 non-zero status, missing
      `sdkInfo.minSdkVersion`, and missing `.py2apk/dex/classes.dex`.
- [ ] Add an optional real-R8 smoke test, skipped when Java or the R8 JAR
      is absent. Compile a tiny project with a manifest component and an
      unreferenced helper. Run the real build. Assert `classes.dex` and
      `.py2apk/r8-mapping.txt` exist. Use the mapping file to check that
      the kept manifest class stays and the unreferenced helper is
      removed. Keep the test offline.
- [ ] Run `python3 -m unittest tests.test_cli_build -v`, `just check`,
      `just lint`, and the full unit suite.

## Phase 3 — Documentation and closeout

- [ ] Update `README.md`, `docs/interals.md`, and `ROADMAP.md`: describe
      R8 release shrinking, active keep rules, `proguard-rules.pro`
      overrides, mapping output, direct JAR inputs, and the toolchain.
      Remove the D8-only build description and the old R8 blocker.
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/r8-jar/evidence.md` with a
      standalone `Verdict: PASS` line and `## Memory Writes`, commit with
      `[goal: r8-jar]`, certify, run `sila goals`, and run `sila handoff`.
