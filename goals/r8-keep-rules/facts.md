# Facts: Generate R8 keep rules from the Android manifest

## Priority
Intermediate state for `r8-jar`. R8 tree shaking removes classes the
shrinker cannot see are reached. Android creates manifest components
through reflection, so those classes must be kept explicitly.

## Current state (verified)

- `Py2APK/cli_setup.py` already caches `r8-9.4.24.jar` under the Maven
  cache and symlinks `r8-9.4.24.jar` into the toolchain directory.
  `Py2APK/cli_build.py` `_find_toolchain` accepts exactly one `r8-*.jar`
  and stores it as `_Toolchain.r8`. No new download is needed for R8.
- `Py2APK/cli_build.py` currently uses `_Toolchain.r8` only as the
  classpath for `com.android.tools.r8.D8`. The R8 CLI help exposes
  `--pg-conf <file>`, `--release`, `--dex`, `--lib`, `--min-api`,
  `--pg-map-output`, and `--no-data-resources`.
- `defusedxml` is already a runtime dependency and is imported by
  `Py2APK/cli_fetch_platform.py` for safe XML parsing. Use it for manifest
  parsing.
- Template manifests use `package="__PACKAGE__"`, resolve after `init`,
  and name components relatively such as `.MainActivity`. The
  `kitchensink` template has several activities; the `weather` template
  has `.MainActivity`. Manifests may have fully qualified names.
- Build scratch output lives under `.py2apk/` and may be deleted. Keep the
  generated keep rules there.

## Design constraints and invariants

- Add `Py2APK/r8_rules.py` with typed functions. A helper reads the
  manifest at the project root and returns resolved component class names.
  Another writes the R8 config and returns its path.
- Read the manifest package from the root `package` attribute. For
  component `android:name` values:
  - a leading `.` appends the value to the package (`package + value`);
  - a name without a dot uses the package prefix (`package + "." + name`),
    matching Android manifest resolution;
  - a dotted or fully qualified name is kept unchanged.
  Resolve names for `<application android:name>`, `<activity>`,
  `<activity-alias android:targetActivity>` when present, `<service>`,
  `<receiver>`, and `<provider>`. Ignore non-component attributes.
- Validate resolved class names as Java binary names (letters, digits,
  `_`, `$`, dot separators; no whitespace or braces) so manifest text
  cannot inject ProGuard directives. Raise a clear error naming the XML
  element/attribute for malformed names or malformed XML.
- Output deterministic keep rules sorted and deduplicated. For each
  component class emit a rule that keeps the class and all of its members,
  e.g. `-keep class com.example.MainActivity { *; }`. Keeping all members is
  safe for Android lifecycle callbacks; tree shaking still removes unused
  dependency and helper classes.
- Write `.py2apk/r8.pro`. If a project root `proguard-rules.pro` exists,
  append its text verbatim after the generated rules with a separating
  newline; missing override file is allowed. Write atomically and avoid
  rewriting identical content when practical.
- Do not change the build command in this goal; `r8-jar` invokes the
  generator. Tests cover the helper directly and ensure relative/full
  names, duplicates, ordering, overrides, and error paths.
- Keep functions small and return early from failing guards (`just lint`
  quality gate).

## Proof and rejection paths

- Table-driven manifest tests:
  - single relative `.MainActivity`;
  - all component tags and application name;
  - fully qualified and unqualified dotted names;
  - duplicate names deduplicated and output sorted;
  - optional `proguard-rules.pro` appended verbatim;
  - missing package errors for relative names;
  - malformed XML and malformed/injection-like class names rejected.
- Idempotency test writes the config twice and checks stable content/path.
- Run `python3 -m unittest tests.test_r8_rules -v`, `just check`,
  `just lint`, and full unit suite. Update `docs/interals.md` build notes
  if helper layout is described.
