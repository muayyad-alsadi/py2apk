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

## Design constraints and invariants

- Default `py2apk build` runs R8 in release mode. Add an optional
  `--debug` flag (`py2apk build --debug [directory]`, `build_project(...,
  debug: bool = False)`) that passes `--debug --no-tree-shaking
  --no-minification` instead of `--release` and `--pg-map-output`, giving
  a fast diagnostic escape hatch without a separate D8 code path.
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
- Call `min_sdk(root)` for every build. Always pass `--min-api`. Report a
  missing or invalid `minSdkVersion` as a clear build error.
- Guard `.py2apk/r8-mapping.txt` with the same symlink safety as
  `.py2apk/r8.pro`: reject a symlinked or directory mapping path (print
  `error: ...` and return 1 before R8). Unlink any stale regular mapping
  file before R8, and unlink any partial mapping file if R8 returns
  non-zero. Keep the mapping file on release success for diagnosis and
  retrace.
- Require `.py2apk/dex/classes.dex` after R8. Before copying outputs,
  remove any stale regular `classes.dex` or `classes[0-9]+.dex` files at
  the project root. Copy all emitted `classes.dex` and `classes[0-9]+.dex`
  files from `.py2apk/dex` to the project root in sorted order before
  apktool and signing. Reject symlinked root `classes*.dex` paths.
- Update `_needs_fetch` to check that recorded dependency JAR symlinks and
  platform JARs are real files. Do not require dependency `.dex` sidecars
  for build. Keep `fetch_jars` dex-sidecar creation unchanged in this
  goal; removing it is a separate cleanup.
- Keep platform JAR recovery, broken dependency JAR recovery, missing
  toolchain recovery, compile failure, Jasmin failure, output discovery,
  and signing behavior.
- Reduce `_package_apk` complexity instead of growing it: split R8
  command construction, R8 input/config preparation, and dex output copy
  into small early-return helpers used by build and tests.
- Tests must inspect the exact R8 argv (release and `--debug`), generated
  rules, mapping path and symlink/failure cleanup, missing dependency JAR
  error, multidex copy and stale dex cleanup, failure paths, and optional
  real R8 smoke behavior (verifying kept and stripped class descriptors
  directly in `classes.dex` bytes as well as mapping output). Do not
  require network.
- Document in `README.md` and `docs/interals.md` that third-party JARs
  with optional compile-only references may need `-dontwarn` rules in
  `proguard-rules.pro` because R8 CLI does not auto-load
  `META-INF/proguard/*.pro`.
- Out of scope: auto-ingesting `META-INF/proguard/*.pro` from JARs,
  resource shrinking, custom obfuscation dictionaries, baseline profiles,
  mapping upload or retrace CLI, env overrides for R8 flags, deleting
  `fetch_jars` dex sidecars, and changing the APK signing flow.
