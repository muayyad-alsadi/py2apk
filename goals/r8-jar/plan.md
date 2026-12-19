# Plan: Shrink APKs with R8 release build

Design is fixed in [`facts.md`](facts.md). Depends on `r8-keep-rules`
and extends its generated keep rules. Keep release shrinking as the
default; `--debug` is the diagnostic escape hatch.

## Phase 1 — Build integration and CLI `--debug` flag

- [x] Run `sila prime` and `sila recall "R8 shrink dex build"`. Claim the
      goal. Run `ripwire . --impact=SYM --legend=compact` for
      `build_project`, `_package_apk`, `_needs_fetch`, `_run_command`,
      `_render_keep_rules`, `write_r8_config`, `fetch_jars`,
      _dex_linked_jars (now removed), and `min_sdk`.
- [x] In `Py2APK/cli.py`, add optional `--debug` flag to the `build`
      subparser and forward `debug=args.debug` to `build_project`. Keep
      default `py2apk build` behavior as release shrinking.
- [x] In `Py2APK/cli_build.py`, update `_needs_fetch` to check recorded
      dependency JAR symlinks and platform JARs with `is_file()`. Drop the
      dependency `.dex` sidecar requirement from build. Keep broken-JAR
      recovery.
- [x] In `Py2APK/cli_fetch_jars.py`, stop calling `_dex_linked_jars` from
      `fetch_jars` so fetch no longer runs D8 or creates unused
      `jars/*.dex` sidecars. Leave the helper functions and their direct
      tests intact for now; remove now-unused imports only if nothing else
      needs them.
- [x] Split R8 packaging into small early-return helpers so `_package_apk`
      complexity decreases:
      - `_r8_command(...)` builds `com.android.tools.r8.R8` argv for
        release (`--release`, `--dex`, `--output .py2apk/dex`, `--lib` per
        platform JAR, `--min-api`, `--pg-conf .py2apk/r8.pro`,
        `--pg-map-output .py2apk/r8-mapping.txt`, `--no-data-resources`,
        app `.class` files, dependency JARs) and debug (`--debug`,
        `--no-tree-shaking`, `--no-minification`, still `--dex`,
        `--output`, `--lib` per platform JAR, `--min-api`,
        `--no-data-resources`, app `.class` files, and dependency JARs;
        omit `--release`, `--pg-conf`, and `--pg-map-output`).
      - `_prepare_mapping_path(work)` rejects a symlinked `.py2apk` and a
        symlinked, directory, or other non-regular `.py2apk/r8-mapping.txt`
        and unlinks any stale regular mapping file. Call it in both
        release and debug modes; release passes `--pg-map-output`, debug
        only clears a stale mapping.
      - `_copy_dex_outputs(dex_root, root)` requires each emitted
        `.py2apk/dex/classes*.dex` to be a regular file and at least
        `classes.dex` to exist; rejects symlinked, directory, or other
        non-regular root `classes*.dex` paths; removes stale regular root
        `classes.dex`/`classes[0-9]+.dex` files; copies all emitted
        `classes.dex`/`classes[0-9]+.dex` files in sorted order; catches
        `OSError` and prints `error: ...` with return 1.
- [x] In `Py2APK/r8_rules.py`, extend `write_r8_config` to include the
      default custom-view rule
      `-keepclasseswithmembers class * extends android.view.View {
      <init>(android.content.Context, android.util.AttributeSet); }`
      after the sorted component rules and before the root override. Emit
      it even when the manifest has no component classes. Keep the
      existing path, symlink, size, and encoding checks.
- [x] In `_package_apk`, validate every dependency JAR from
      `dex_jars(root / "jars.db")` with `is_file()` (printing
      `error: dependency jar is missing: ...` and `run: py2apk fetch_jars`
      on failure). Call `min_sdk(root)` once, catch `RuntimeError`,
      `TypeError`, and `ValueError`, print `error: ...`, and return 1
      before R8 runs on missing or invalid `minSdkVersion`.
- [x] In release mode, call `write_r8_config(root)` before R8 (catching
      `ValueError`/`OSError`, printing `error: ...`, and returning 1
      without running R8, apktool, or signing). Call
      `_prepare_mapping_path(work)` in both modes; in debug mode skip
      `write_r8_config` and `--pg-conf`/`--pg-map-output` so broken keep
      rules do not block triage. Run R8 through `_run_command`. On
      non-zero status, remove any partial `.py2apk/r8-mapping.txt` and
      return 1. On success, run `_copy_dex_outputs`, keep the release
      mapping file, then run apktool and signing unchanged.
- [x] Remove `jar_needs_dex` and `project_dex_files` imports/use from
      build. Keep platform JAR recovery before R8. Keep Jasmin output,
      signing, and failure cleanup behavior.

## Phase 2 — Tests in `tests/test_cli_build.py` and `tests/test_cli.py`

- [x] Add CLI parsing test in `tests/test_cli.py` for `py2apk build`
      (default `debug=False`) and `py2apk build --debug` (`debug=True`).
- [x] Update fixtures and D8-specific tests in `tests/test_cli_build.py`
      to detect `com.android.tools.r8.R8`. Rename tests and assertions for
      R8. Update `_add_cached_dependency` fixtures so dependency JARs need
      no `.dex` sidecar.
- [x] Update `tests/test_r8_rules.py` expected config bytes for the
      default custom-view rule, including a manifest with no component
      classes and a root override. Keep all existing rejection tests.
- [x] Add or update a test proving `fetch_jars` does not call
      `_dex_linked_jars` or create dependency `.dex` sidecars, while direct
      helper tests in `tests/test_jars.py` still pass.
- [x] Assert the exact R8 command for both release and `--debug`:
      - Release: `--release`, `--dex`, `--no-data-resources`, `--output`
        `.py2apk/dex`, `--lib` platform JARs, `--min-api` matching
        `minSdkVersion`, `--pg-conf` `.py2apk/r8.pro`, `--pg-map-output`
        `.py2apk/r8-mapping.txt`, app `.class` files, dependency JAR
        symlinks, and no dependency `.dex` inputs.
      - Debug: `--debug`, `--no-tree-shaking`, `--no-minification`,
        `--dex`, `--output`, `--lib`, `--min-api`, `--no-data-resources`,
        app classes, dependency JARs, no `--release`, no `--pg-conf`, no
        `--pg-map-output`, no `.py2apk/r8.pro` generation, and stale
        mapping removal. Also assert debug ignores a broken
        `proguard-rules.pro`.
- [x] Add tests that release build generates `.py2apk/r8.pro` with
      manifest component rules, the default custom-view rule, and a root
      `proguard-rules.pro` override. Add rejection tests for invalid
      manifest, symlinked override, oversized override, symlinked
      `.py2apk`, symlinked `.py2apk/r8.pro`, and symlinked or directory
      `.py2apk/r8-mapping.txt`; assert build returns 1 before R8 runs.
- [x] Add tests that a missing dependency `.dex` sidecar does not block
      build when the dependency JAR exists, a broken dependency JAR
      symlink still triggers `fetch_jars`, and a missing dependency JAR at
      packaging time returns 1 with `py2apk fetch_jars` hint before R8.
      Preserve missing platform recovery, cold-start platform fetch,
      missing toolchain, compile failure, Jasmin failure, missing output,
      and signing tests.
- [x] Add tests for stale mapping removal in both modes, partial mapping
      cleanup on R8 non-zero status, missing `sdkInfo.minSdkVersion`,
      non-integer `minSdkVersion`, malformed `sdkInfo`, missing
      `.py2apk/dex/classes.dex`, multidex `classes2.dex` copy, stale root
      `classes2.dex` cleanup, and rejection of root `classes*.dex`
      symlinks/directories before removal.
- [x] Add an optional real-R8 smoke test, skipped unless Java, Jasmin,
      the R8 JAR, and a cached platform `android.jar` are present. Compile
      a tiny project with a manifest component and an unreferenced helper.
      Run compile, Jasmin, and real R8 (mock apktool and signing when
      needed). Assert `classes.dex` and `.py2apk/r8-mapping.txt` exist.
      Inspect `classes.dex` bytes directly to prove the kept manifest
      class descriptor is present and the unreferenced helper descriptor
      is absent. Keep the test offline and do not require setup.
- [x] Run `python3 -m unittest tests.test_cli tests.test_cli_build -v`,
      `just check`, `just lint`, and the full unit suite.

## Phase 3 — Documentation and closeout

- [x] Update `README.md`, `docs/interals.md`, and `ROADMAP.md`: describe
      R8 release shrinking, `--debug` mode (including that it ignores
      `.py2apk/r8.pro` and `proguard-rules.pro`), active keep rules
      including the default custom-view rule, `proguard-rules.pro`
      overrides (including `-dontwarn` guidance for third-party JARs with
      optional references), mapping output, multidex copy and stale dex
      cleanup, direct JAR inputs, and fetch no longer creating dependency
      `.dex` sidecars. Remove the D8-only build description and the old R8
      blocker.
- [x] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [x] Run `sila facts verify`, write `goals/r8-jar/evidence.md` with a
      standalone `Verdict: PASS` line and `## Memory Writes`, commit with
      `[goal: r8-jar]`, certify, run `sila goals`, and run `sila handoff`.
