# Plan: Shrink APKs with R8 release build

Design is fixed in [`facts.md`](facts.md). Depends on `r8-keep-rules`.
Keep `Py2APK/r8_rules.py` as shipped; this goal wires it into build.

## Phase 1 — Build integration and CLI `--debug` flag

- [ ] Run `sila prime` and `sila recall "R8 shrink dex build"`. Claim the
      goal. Run `ripwire . --impact=SYM --legend=compact` for
      `build_project`, `_package_apk`, `_needs_fetch`, and `_run_command`.
- [ ] In `Py2APK/cli.py`, add optional `--debug` flag to the `build`
      subparser and forward `debug=args.debug` to `build_project`. Keep
      default `py2apk build` behavior as release shrinking.
- [ ] In `Py2APK/cli_build.py`, update `_needs_fetch` to check recorded
      dependency JAR symlinks and platform JARs with `is_file()`. Drop the
      dependency `.dex` sidecar requirement from build. Keep broken-JAR
      recovery and preserve `fetch_jars` dex-sidecar creation for now.
- [ ] Split R8 packaging into small early-return helpers so `_package_apk`
      complexity decreases:
      - `_r8_command(...)` builds `com.android.tools.r8.R8` argv for
        release (`--release`, `--dex`, `--output .py2apk/dex`, `--lib` per
        platform JAR, `--min-api`, `--pg-conf .py2apk/r8.pro`,
        `--pg-map-output .py2apk/r8-mapping.txt`, `--no-data-resources`,
        app `.class` files, dependency JARs) and debug (`--debug`,
        `--no-tree-shaking`, `--no-minification`, omitting `--pg-conf` and
        `--pg-map-output`).
      - `_prepare_mapping_path(work)` rejects a symlinked or directory
        `.py2apk/r8-mapping.txt` and unlinks any stale regular file.
      - `_copy_dex_outputs(dex_root, root)` requires `classes.dex`,
        rejects symlinked root `classes*.dex`, removes stale root
        `classes*.dex`, and copies all emitted `classes*.dex` files in
        sorted order.
- [ ] In `_package_apk`, validate every dependency JAR from
      `dex_jars(root / "jars.db")` with `is_file()` (printing
      `error: dependency jar is missing: ...` and `run: py2apk fetch_jars`
      on failure). Call `min_sdk(root)` once and report `RuntimeError`
      clearly.
- [ ] In release mode, call `write_r8_config(root)` before R8 (catching
      `ValueError`/`OSError`, printing `error: ...`, and returning 1
      without running R8, apktool, or signing) and call
      `_prepare_mapping_path(work)`. Run R8 through `_run_command`. On
      non-zero status, remove any partial `.py2apk/r8-mapping.txt` and
      return 1. On success, run `_copy_dex_outputs`, keep the mapping file,
      then run apktool and signing unchanged.
- [ ] Remove `project_dex_files` use from build. Keep platform JAR
      recovery before R8. Keep Jasmin output, signing, and failure cleanup
      behavior.

## Phase 2 — Tests in `tests/test_cli_build.py` and `tests/test_cli.py`

- [ ] Add CLI parsing test in `tests/test_cli.py` for `py2apk build`
      (default `debug=False`) and `py2apk build --debug` (`debug=True`).
- [ ] Update fixtures and D8-specific tests in `tests/test_cli_build.py`
      to detect `com.android.tools.r8.R8`. Rename tests and assertions for
      R8.
- [ ] Assert the exact R8 command for both release and `--debug`:
      - Release: `--release`, `--dex`, `--no-data-resources`, `--output`
        `.py2apk/dex`, `--lib` platform JARs, `--min-api` matching
        `minSdkVersion`, `--pg-conf` `.py2apk/r8.pro`, `--pg-map-output`
        `.py2apk/r8-mapping.txt`, app `.class` files, dependency JAR
        symlinks, and no dependency `.dex` inputs.
      - Debug: `--debug`, `--no-tree-shaking`, `--no-minification`, no
        `--release`, no `--pg-conf`, no `--pg-map-output`, and no
        `.py2apk/r8.pro` generation.
- [ ] Add tests that release build generates `.py2apk/r8.pro` and includes
      a root `proguard-rules.pro` override. Add rejection tests for invalid
      manifest, symlinked override, oversized override, symlinked
      `.py2apk/r8.pro`, and symlinked `.py2apk/r8-mapping.txt`; assert
      build returns 1 before R8 runs.
- [ ] Add tests that a missing dependency `.dex` sidecar does not block
      build when the dependency JAR exists, a broken dependency JAR
      symlink still triggers `fetch_jars`, and a missing dependency JAR at
      packaging time returns 1 with `py2apk fetch_jars` hint before R8.
      Preserve missing platform recovery, cold-start platform fetch,
      missing toolchain, compile failure, Jasmin failure, missing output,
      and signing tests.
- [ ] Add tests for stale mapping removal, partial mapping cleanup on R8
      non-zero status, missing `sdkInfo.minSdkVersion`, missing
      `.py2apk/dex/classes.dex`, multidex `classes2.dex` copy, and stale
      root `classes2.dex` cleanup.
- [ ] Add an optional real-R8 smoke test, skipped when Java or the R8 JAR
      is absent. Compile a tiny project with a manifest component and an
      unreferenced helper. Run the real build. Assert `classes.dex` and
      `.py2apk/r8-mapping.txt` exist. Inspect `classes.dex` bytes directly
      to prove the kept manifest class descriptor is present and the
      unreferenced helper descriptor is absent. Keep the test offline.
- [ ] Run `python3 -m unittest tests.test_cli tests.test_cli_build -v`,
      `just check`, `just lint`, and the full unit suite.

## Phase 3 — Documentation and closeout

- [ ] Update `README.md`, `docs/interals.md`, and `ROADMAP.md`: describe
      R8 release shrinking, `--debug` mode, active keep rules,
      `proguard-rules.pro` overrides (including `-dontwarn` guidance for
      third-party JARs with optional references), mapping output, multidex
      copy, direct JAR inputs, and the toolchain. Remove the D8-only build
      description and the old R8 blocker.
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/r8-jar/evidence.md` with a
      standalone `Verdict: PASS` line and `## Memory Writes`, commit with
      `[goal: r8-jar]`, certify, run `sila goals`, and run `sila handoff`.
