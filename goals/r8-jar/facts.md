# Facts: Shrink APKs with R8 release build

## Priority
This is the requested `r8_jar` goal: use R8 to shrink the produced APK
(tree shaking and release optimization). It depends on `r8-keep-rules`,
which is already shipped.

## Current state (verified)

- `py2apk setup` already retrieves R8/D8 9.4.24 from Google Maven as
  `com/android/tools/r8/9.4.24/r8-9.4.24.jar` (`Py2APK/cli_setup.py`
  `MAVEN_JARS`). `_find_toolchain` recognizes `r8-*.jar` as
  `_Toolchain.r8`. The jar is present in `jars/` and the cache.
- `Py2APK/r8_rules.py` ships `write_r8_config(project_root: Path) -> Path`
  from `r8-keep-rules`. It parses `AndroidManifest.xml` with `defusedxml`
  and the Android namespace URI. It writes sorted unique
  `-keep class <name> { *; }` rules plus an optional root
  `proguard-rules.pro` verbatim to `.py2apk/r8.pro`. It rejects symlinked
  manifest, override, `.py2apk`, and `.py2apk/r8.pro` paths, and inputs
  over 1 MiB. Invalid manifests and names raise `ValueError`.
  `py2apk build` does not call it yet.
- `Py2APK/cli_build.py` runs this order: `_needs_fetch` and `fetch_jars`,
  `compile_project`, toolchain lookup, Jasmin into `.py2apk/classes/`,
  `_package_apk`, apktool, and signing. `_package_apk` currently has high
  complexity (`cx=21, ccx=16`) and invokes D8 with `--output .py2apk/dex`,
  `--lib` platform jars, optional `--min-api` only when dependency dex
  exists, app class files, and dependency `.dex` files from
  `project_dex_files`. It copies only `.py2apk/dex/classes.dex` to root
  `classes.dex`, then runs apktool and signing.
- `Py2APK/jar_index.py` `dex_jars(database_path)` returns project
  dependency JAR paths with kinds `direct` and `transitive`. Despite its
  name, it returns JAR paths, not `.dex` paths.
  `library_jars(database_path)` returns platform JAR paths.
  `Py2APK/cli_fetch_jars.py` `project_dex_files` returns `jars/<stem>.dex`
  sidecars that `fetch_jars` creates. `_needs_fetch` currently checks both
  recorded file paths and `jar_needs_dex`.
- `min_sdk(project_root)` reads `sdkInfo.minSdkVersion` from
  `apktool.yml` and raises `RuntimeError` if it is missing. Existing build
  tests mock `_run_command` and detect the dex stage by
  `com.android.tools.r8.D8`; their fixture includes `sdkInfo.minSdkVersion`.
- R8 CLI 9.4.24 supports `--release`, `--debug`, `--dex`, `--output`,
  `--lib`, `--min-api`, `--pg-conf`, `--pg-map-output`,
  `--no-tree-shaking`, `--no-minification`, and `--no-data-resources`.
  R8 reads app class files and dependency JARs. D8 ignores JAR resources.
  Use `--no-data-resources` to keep class-only dex output; verify it in
  the real R8 smoke test.
- R8 CLI in `--release` mode does not automatically read
  `META-INF/proguard/*.pro` inside dependency JARs, and treats missing
  compile-only classes referenced by third-party JARs as errors unless
  suppressed in `proguard-rules.pro` (for example with `-dontwarn`).
- `docs/interals.md` still describes the D8 stage. `README.md` and
  `ROADMAP.md` still describe the pre-R8 build.
- Templates ship `minSdkVersion: 21`. R8 keep rules currently cover only
  manifest classes; a custom `android.view.View` subclass inflated from a
  layout is invisible to R8 and can be removed or renamed in release.
- `fetch_jars` calls _dex_linked_jars (now removed) to run D8 once per dependency and
  creates `jars/<stem>.dex` sidecars. After the R8 build change no caller
  uses those sidecars during build, so the D8 pass is redundant.
- `min_sdk` can raise `RuntimeError` for missing keys or `TypeError` /
  `ValueError` for malformed `apktool.yml` values.

## Design constraints and invariants

- Default `py2apk build` runs R8 in release mode. Add an optional
  `--debug` flag (`py2apk build --debug [directory]`, `build_project(...,
  debug: bool = False)`) that passes `--debug --no-tree-shaking
  --no-minification` instead of `--release`, `--pg-conf`, and
  `--pg-map-output`, giving a fast diagnostic escape hatch without a
  separate D8 code path. Debug still passes `--min-api`, `--lib`,
  `--no-data-resources`, app classes, and dependency JARs. Debug ignores
  both generated keep rules and root `proguard-rules.pro`; document this.
- Extend `Py2APK/r8_rules.py` so `write_r8_config(root)` writes the sorted
  unique manifest component `-keep class <name> { *; }` rules, one default
  `-keepclasseswithmembers class * extends android.view.View {
  <init>(android.content.Context, android.util.AttributeSet); }` rule,
  and then the optional root `proguard-rules.pro` override verbatim. The
  default rule is present even when the manifest has no components. Keep
  the existing symlink, size, encoding, and path safety checks.
- In release mode, build calls `write_r8_config(root)` once after compile
  and before R8. Catch `ValueError` and `OSError`. Print `error: ...` to
  stderr and return 1 before R8 or apktool runs. The generated
  `.py2apk/r8.pro` must be used directly. The root `proguard-rules.pro`
  override must reach R8. In `--debug` mode, skip `write_r8_config` and
  `--pg-conf` / `--pg-map-output` so broken keep rules do not block debug
  triage.
- Build the release R8 command with these flags:
  `java -cp <toolchain.r8> com.android.tools.r8.R8 --release --dex
  --output <root>/.py2apk/dex --lib <platform jar...>
  --min-api <min_sdk(root)> --pg-conf <root>/.py2apk/r8.pro
  --pg-map-output <root>/.py2apk/r8-mapping.txt --no-data-resources
  <app .class files...> <dependency jars from dex_jars(root/"jars.db")...>`.
  In `--debug` mode, replace `--release`, `--pg-conf ...`, and
  `--pg-map-output ...` with `--debug --no-tree-shaking
  --no-minification`.
  Pass one `--lib` per platform jar. Pass app class files and dependency
  JAR paths as program inputs. Do not pass dependency `.dex` sidecars to
  R8.
- Validate every dependency JAR path returned by `dex_jars(root / "jars.db")`
  with `is_file()` before R8. If any is missing, print
  `error: dependency jar is missing: <path>` and `run: py2apk fetch_jars`,
  and return 1 before R8 runs.
- Call `min_sdk(root)` for every build, including `--debug`. Always pass
  `--min-api`. Catch `RuntimeError`, `TypeError`, and `ValueError` and
  report a missing or invalid `minSdkVersion` as a clear build error
  before R8 runs.
- Guard `.py2apk/r8-mapping.txt` with the same symlink safety as
  `.py2apk/r8.pro`: reject a symlinked `.py2apk`, and a symlinked or
  directory mapping path (print `error: ...` and return 1 before R8).
  Unlink any stale regular mapping file before R8 in both modes, and
  unlink any partial mapping file if R8 returns non-zero. Keep the mapping
  file on release success for diagnosis and retrace. In `--debug` mode,
  unlink a stale mapping file but do not pass `--pg-map-output`.
- Require `.py2apk/dex/classes.dex` after R8 and require every copied
  `classes.dex`/`classes[0-9]+.dex` output to be a regular file. Before
  copying outputs, check every existing root `classes*.dex` path; reject
  symlinked, directory, or other non-regular paths with `error: ...` and
  return 1. Remove stale regular `classes.dex` or `classes[0-9]+.dex`
  files, then copy all emitted `classes.dex` and `classes[0-9]+.dex` files
  from `.py2apk/dex` to the project root in sorted order before apktool
  and signing. Catch `OSError` from removal or copying and report it.
- Update `_needs_fetch` to check that recorded dependency JAR symlinks and
  platform JARs are real files. Do not require dependency `.dex` sidecars
  for build. Stop calling _dex_linked_jars from `fetch_jars` so
  `fetch_jars` no longer runs D8 or creates unused `jars/*.dex` sidecars.
  Keep the existing helper functions and their direct tests for now.
- Keep platform JAR recovery, broken dependency JAR recovery, missing
  toolchain recovery, compile failure, Jasmin failure, output discovery,
  and signing behavior.
- Reduce `_package_apk` complexity instead of growing it: split R8
  command construction, R8 input/config preparation, and dex output copy
  into small early-return helpers used by build and tests.
- Tests must inspect the exact R8 argv (release and `--debug`), generated
  rules including the default custom-view rule and no-component manifests,
  mapping path and symlink/failure cleanup, root dex symlink/directory
  rejection, missing dependency JAR error, fetch without sidecar creation,
  multidex copy and stale dex cleanup, minSdk errors, failure paths, and
  optional real R8 smoke behavior (verifying kept and stripped class
  descriptors directly in `classes.dex` bytes as well as mapping output).
  The real smoke test skips unless Java, Jasmin, R8, and a cached platform
  `android.jar` are present, and it must not require network or setup.
- Document in `README.md` and `docs/interals.md` that third-party JARs
  with optional compile-only references may need `-dontwarn` rules in
  `proguard-rules.pro` because R8 CLI does not auto-load
  `META-INF/proguard/*.pro`.
- Out of scope: auto-ingesting `META-INF/proguard/*.pro` from JARs,
  resource shrinking, custom obfuscation dictionaries, baseline profiles,
  mapping upload or retrace CLI, env overrides for R8 flags, deleting the
  `link_jar_dex`/`ensure_jar_dex` helpers and their direct tests, and
  changing the APK signing flow.

## Corrections found during the work

These replace the statements above.

- R8 CLI 9.4.24 does read `META-INF/proguard/*.pro` from dependency JARs, also
  with `--no-data-resources`. `--pg-conf-output` lists `gson.pro` and
  `okhttp3.pro` for the `weather` template.
- Debug also passes `--map-diagnostics:MissingDefinitionsDiagnostic error
  warning`. Without tree shaking, R8 reports each missing compile-only class as
  an error. Debug reads no `-dontwarn` rule, so the `weather` template could not
  build in debug.
- The dex sidecar helpers in `Py2APK/cli_fetch_jars.py` and their direct tests
  are removed. The plan kept them for now. The code review of PR #16 asked to
  remove them, because no code used them.

## Git Pin Points
- goal claimed: `cc8576a`
- goal first verification passed: `833d5af`
- goal last verification passed: `5bc7637`
