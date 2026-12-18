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
- Template manifests use
  `xmlns:android="http://schemas.android.com/apk/res/android"`,
  `package="__PACKAGE__"`, resolve after `init`, and name components
  relatively such as `.MainActivity`. The `kitchensink` template has
  several activities; the `weather` template has `.MainActivity`. Manifests
  may have fully qualified names.
- Existing build tests use minimal manifests such as
  `<manifest package='new' />` with no `<application>`. A manifest with no
  components must produce a valid empty generated section, not an error.
  The package name `new` in that fixture must pass the lexical check; do
  not reject Java keywords.
- Build scratch output lives under `.py2apk/` and may be deleted. Keep the
  generated keep rules there.

## Design constraints and invariants

- Add `Py2APK/r8_rules.py` with typed functions. One helper reads the
  project manifest and returns sorted, unique, resolved component class
  names. `write_r8_config(project_root: Path) -> Path` renders the rules,
  writes `.py2apk/r8.pro`, and returns its path.
- Parse `<project_root>/AndroidManifest.xml` with
  `defusedxml.ElementTree`. Catch defusedxml and XML parse errors and raise
  `ValueError` with the manifest path and line/column if available. Require
  a `<manifest>` root. Read attributes by the Android namespace URI
  `{http://schemas.android.com/apk/res/android}`, not by literal
  `android:name` text. XML prefix spelling must not matter.
- Read the root `package` attribute as an unqualified attribute. Resolve
  names from `<application>` attributes and direct `<application>` children:
  - `<application>`: `android:name`, `android:backupAgent`,
    `android:appComponentFactory`, `android:manageSpaceActivity`;
  - direct child `<activity>`, `<service>`, `<receiver>`, `<provider>`:
    `android:name`;
  - direct child `<activity-alias>`: `android:targetActivity` only. Do not
    treat its `android:name` as a class; that value is an alias identifier.
  Ignore missing attributes, other attributes, and nested
  `<intent-filter>`/`<action>`/`<category>`/`<meta-data>` names.
- Resolve each value by this Android rule:
  - a leading `.` appends the value to the package (`package + value`);
  - a value without a dot uses `package + "." + value`;
  - a value with a dot and no leading `.` is already qualified; keep it
    unchanged.
  Require a non-empty, valid package only when a value starts with `.` or
  has no dot. A missing package is allowed when there are no components or
  all components are fully qualified. An `<application>` element is optional.
- Validate the package (when used) and every resolved class name as an
  ASCII Java binary name. Every dot-separated segment must match
  `[A-Za-z_$][A-Za-z0-9_$]*`. Reject empty segments, leading/trailing or
  repeated dots, whitespace, and ProGuard punctuation (`*`, `?`, `{`, `}`,
  `;`, `#`, newlines). This whitelist stops manifest text from injecting
  ProGuard directives. Do not reject Java keywords; the existing fixture
  package `new` must pass. On missing package, invalid package, or invalid
  class name, raise `ValueError` naming the manifest path, element,
  attribute, and raw value.
- Render deterministic rules sorted by class name and deduplicated. Emit
  one line per class: `-keep class <name> { *; }`. Keep all members of
  manifest component classes so Android lifecycle callbacks and reflection
  stay safe. Tree shaking still removes unreachable helper and dependency
  classes. When there are no classes, the generated section is empty.
- Write bytes to `.py2apk/r8.pro`. Create the `.py2apk` directory if needed.
  If root `proguard-rules.pro` exists, append its bytes verbatim after the
  generated rules. Generated rules end with `\n`, so one newline separates
  the sections. If there are no generated rules, output the override bytes
  unchanged. A missing override is allowed; a non-file override path is a
  `ValueError`. Write a temporary file in `.py2apk/` and replace atomically
  with `os.replace`. Skip the replace when existing bytes are already equal.
- Do not change `Py2APK/cli_build.py` or the build command in this goal.
  `r8-jar` invokes `write_r8_config`. Tests cover the helper directly and
  ensure namespace handling, relative/full names, duplicates, ordering,
  overrides, empty manifests, and error paths.
- Keep functions small and return early from failing guards (`just lint`
  quality gate).

## Proof and rejection paths

- Table-driven manifest tests with real `xmlns:android` declarations:
  - relative `.MainActivity`, unqualified `MainActivity`, fully qualified
    `com.other.Thing`, package placeholder `__PACKAGE__`, and a `$` inner
    class name;
  - all component tags, `activity-alias` `targetActivity`, and all four
    `<application>` reflection attributes;
  - `activity-alias` `android:name`, nested `<action>`/`<category>`/
    `<meta-data>` `android:name`, and non-component attributes stay out of
    the rules;
  - duplicate names deduplicated and output sorted;
  - manifest with no `<application>` or no package produces empty generated
    rules; fully qualified names work without a package; missing package
    with `.MainActivity` or bare `MainActivity` fails.
- Override and writer tests:
  - optional `proguard-rules.pro` appended byte-for-byte, including
    comments, CRLF, and no trailing newline;
  - empty generated rules plus override equals the override bytes;
  - missing override allowed; `.py2apk/r8.pro` path and parent creation;
  - idempotency test writes twice and checks stable content/path and no
    rewrite when bytes match.
- Rejection tests:
  - missing manifest, malformed XML, non-`<manifest>` root;
  - invalid package for a relative name;
  - malformed/injection-like class names: whitespace, newline, braces,
    `;`, `*`, `@string/...`, leading/trailing/repeated dots;
  - errors name the manifest path, element, attribute, and raw value.
- Run `python3 -m unittest tests.test_r8_rules -v`, `just check`,
  `just lint`, and full unit suite. Update `docs/interals.md` with a short
  note that `Py2APK/r8_rules.py` produces `.py2apk/r8.pro` keep rules, but
  do not describe it as active build behavior until `r8-jar`.

## Git Pin Points
- goal claimed: `35e776e`
- goal first verification passed: `2619b9e`
- goal last verification passed: `5d99f82`
