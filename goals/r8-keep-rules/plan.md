# Plan: Generate R8 keep rules from the Android manifest

Design is fixed in [`facts.md`](facts.md). This goal supplies the config
generator used by `r8-jar`.

## Phase 1 — Manifest parser and rule renderer

- [ ] Run `sila prime` and `sila recall "R8 keep rules AndroidManifest"`.
      Claim the goal. Run `ripwire . --impact=SYM --legend=compact` for
      each existing function or method to edit.
- [ ] Add `Py2APK/r8_rules.py` with a typed helper such as
      `manifest_component_classes(project_root: Path) -> tuple[str, ...]`
      and `write_r8_config(project_root: Path) -> Path`.
- [ ] Parse `AndroidManifest.xml` with `defusedxml.ElementTree`, require a
      `<manifest>` root, read attributes through the Android namespace URI
      `{http://schemas.android.com/apk/res/android}`, and collect:
      `<application>` `android:name`, `android:backupAgent`,
      `android:appComponentFactory`, `android:manageSpaceActivity`; direct
      child `<activity>`/`<service>`/`<receiver>`/`<provider>`
      `android:name`; and direct child `<activity-alias>`
      `android:targetActivity` only. Ignore alias `android:name` and nested
      action/category/meta-data names.
- [ ] Resolve package-relative names (leading `.` appends to package; no
      dot prefixes package; dotted names stay unchanged). Require a valid
      package only for relative or unqualified names. Allow no
      `<application>`, no package with no relative names, and package names
      that are Java keywords. Validate package and resolved names with
      ASCII Java binary identifier segments `[A-Za-z_$][A-Za-z0-9_$]*`.
      Raise `ValueError` for missing/unreadable/malformed manifest, bad
      root, bad package, or bad class name; include path, element,
      attribute, and raw value. Catch XML and defusedxml errors.
- [ ] Render sorted unique `-keep class <name> { *; }` lines ending in
      `\n`. Create `.py2apk/`, append root `proguard-rules.pro` bytes
      verbatim (empty generated section leaves override bytes unchanged;
      missing override allowed; non-file override raises `ValueError`).
      Write a temp file in `.py2apk/` and replace with `os.replace`; skip
      rewrite when existing bytes match. Return `.py2apk/r8.pro`.

## Phase 2 — Proof in `tests/test_r8_rules.py`

- [ ] Add table-driven tests with real `xmlns:android` manifests for
      relative, unqualified, fully qualified, package `__PACKAGE__`, `$`
      inner names, duplicate sorting, all component tags,
      `activity-alias` targetActivity, all four application attributes,
      ignored alias/nested names, empty manifest/no package, fully qualified
      names without package, and existing fixture package `new`.
- [ ] Add override and writer tests for byte-for-byte append (comments,
      CRLF, no trailing newline), override with empty generated rules,
      missing override, `.py2apk` creation, and idempotent no-rewrite
      content/path.
- [ ] Add rejection tests for missing manifest, malformed XML, non-manifest
      root, relative/unqualified name missing package, invalid package, and
      injection-like class names. Assert error text names path, element,
      attribute, and raw value.
- [ ] Run `python3 -m unittest tests.test_r8_rules -v`, `just check`,
      `just lint`, and full unit suite.

## Phase 3 — Documentation and closeout

- [ ] Confirm `Py2APK/cli_build.py` and build behavior are unchanged. Add a
      brief `docs/interals.md` note that `Py2APK/r8_rules.py` generates
      `.py2apk/r8.pro` keep rules; do not claim the build invokes it yet
      (`r8-jar` owns build-stage docs).
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/r8-keep-rules/evidence.md`
      with a standalone `Verdict: PASS` line and `## Memory Writes`,
      commit with `[goal: r8-keep-rules]`, certify, run `sila goals`,
      and run `sila handoff`.
