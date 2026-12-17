# Plan: Shrink APKs with R8 release build

Design is fixed in [`facts.md`](facts.md). Depends on `r8-keep-rules`.

## Phase 1 — Build integration

- [ ] Run `sila prime` and `sila recall "R8 shrink dex build"`. Claim the
      goal. Run `ripwire . --impact=SYM --legend=compact` for each
      function to edit.
- [ ] Update `Py2APK/cli_build.py` `_package_apk` (and helpers as needed)
      to generate `.py2apk/r8.pro` through `write_r8_config`, build the R8
      command with `com.android.tools.r8.R8`, `--release`, `--dex`,
      `--output .py2apk/dex`, `--lib` platform jars, `--min-api`,
      `--pg-conf .py2apk/r8.pro`, mapping output
      `.py2apk/r8-mapping.txt`, app class files, and dependency jars from
      `dex_jars(root / "jars.db")`.
- [ ] Add/update `Py2APK/jar_index.py` or `Py2APK/cli_fetch_jars.py`
      helpers only if needed to expose program dependency jars cleanly.
      Keep platform libraries as `--lib` and keep missing-file recovery
      messages actionable.
- [ ] Ensure R8 produces `classes.dex` and copy it to root before apktool
      and signing; stop with clear errors on config generation or R8
      failure.

## Phase 2 — Tests in `tests/test_cli_build.py`

- [ ] Update D8-specific assertions to assert the R8 command: program
      inputs are app class files and dependency jars (not `.dex`), platform
      jar is `--lib`, `--min-api` matches `minSdkVersion`, `--pg-conf`
      points to `.py2apk/r8.pro`, mapping output is passed, and `--release`
      and `--dex` are present.
- [ ] Add tests that build generates `.py2apk/r8.pro` with manifest keep
      rules and fails cleanly when config generation fails.
- [ ] Preserve/update tests for compile failure, missing toolchain, missing
      platform recovery, broken dependency symlink, missing dependency
      fallback, output discovery, and signing. Add an optional real-R8 smoke
      test skipped when Java/Jasmin/R8 jar is absent, proving an unused
      class is removed from the dex output.
- [ ] Run `python3 -m unittest tests.test_cli_build -v`, `just check`,
      `just lint`, and full unit suite.

## Phase 3 — Documentation and closeout

- [ ] Update `README.md`, `docs/interals.md`, and `ROADMAP.md` for R8
      shrinking, keep rules, `proguard-rules.pro` overrides, mapping output,
      and toolchain usage. Verify docs with
      `ripwire . --doc-drift --legend=compact`.
- [ ] Run `ripwire . --quality-delta --legend=compact` and fix quality
      regressions; run `sila facts verify`, write
      `goals/r8-jar/evidence.md` with a standalone `Verdict: PASS` line and
      `## Memory Writes`, commit with `[goal: r8-jar]`, certify, run
      `sila goals`, and run `sila handoff`.
