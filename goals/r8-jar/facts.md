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
  `_package_apk`, apktool, and signing. `_package_apk` currently invokes
  D8 with `--output .py2apk/dex`, `--lib` platform jars, optional
  `--min-api` only when dependency dex exists, app class files, and
  dependency `.dex` files from `project_dex_files`. It copies
  `.py2apk/dex/classes.dex` to root `classes.dex`, then runs apktool and
  signing.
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
- R8 CLI 9.4.24 supports `--release`, `--dex`, `--output`, `--lib`,
  `--min-api`, `--pg-conf`, `--pg-map-output`, and `--no-data-resources`.
  R8 reads app class files and dependency JARs. D8 ignores JAR resources.
  Use `--no-data-resources` to keep class-only dex output; verify it in
  the real R8 smoke test.
- `docs/interals.md` still describes the D8 stage. `README.md` and
  `ROADMAP.md` still describe the pre-R8 build.

## Design constraints and invariants

- Build calls `write_r8_config(root)` once after compile and before R8.
  Catch `ValueError` and `OSError`. Print `error: ...` to stderr and return
  1 before R8 or apktool runs. The generated `.py2apk/r8.pro` must be used
  directly. The root `proguard-rules.pro` override must reach R8.
- Build the R8 command with these flags:
  `java -cp <toolchain.r8> com.android.tools.r8.R8 --release --dex
  --output <root>/.py2apk/dex --lib <platform jar...>
  --min-api <min_sdk(root)> --pg-conf <root>/.py2apk/r8.pro
  --pg-map-output <root>/.py2apk/r8-mapping.txt --no-data-resources
  <app .class files...> <dependency jars from dex_jars(root/"jars.db")...>`.
  Pass one `--lib` per platform jar. Pass app class files and dependency
  JAR paths as program inputs. Do not pass dependency `.dex` sidecars to
  R8.
- Call `min_sdk(root)` for every build. Always pass `--min-api`. Report a
  missing or invalid `minSdkVersion` as a clear build error.
- Remove any stale `.py2apk/r8-mapping.txt` before R8. Require
  `.py2apk/dex/classes.dex` after R8. Copy it to root `classes.dex` before
  apktool and signing. Keep the mapping file on success for diagnosis and
  retrace.
- Update `_needs_fetch` to check that recorded dependency JAR symlinks and
  platform JARs are real files. Do not require dependency `.dex` sidecars
  for build. Keep `fetch_jars` dex-sidecar creation unchanged in this
  goal; removing it is a separate cleanup.
- Keep platform JAR recovery, broken dependency JAR recovery, missing
  toolchain recovery, compile failure, Jasmin failure, output discovery,
  and signing behavior. Keep the `py2apk build` command syntax unchanged.
- Keep `Py2APK/cli_build.py` helpers small and return early. Put R8 command
  construction in one helper used by build and tests.
- Tests must inspect the exact R8 argv, generated rules, mapping path,
  failure paths, and optional real R8 smoke behavior. Do not require
  network.
- Out of scope: resource shrinking, custom obfuscation dictionaries,
  baseline profiles, mapping upload or retrace CLI, env overrides for R8
  flags, deleting `fetch_jars` dex sidecars, and changing the APK signing
  flow.
