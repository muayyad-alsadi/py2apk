# Goal: Shrink APKs with R8 release build

## Goal Description

Use the R8 shrinker already fetched by `py2apk setup` in the APK build.
Replace the D8-only packaging step with `com.android.tools.r8.R8` in
release mode, passing app class files and dependency jars as program inputs,
the platform jar as `--lib`, `--min-api`, the generated
`.py2apk/r8.pro` keep rules, and a mapping output. R8 removes unused
dependency and app code and writes the shrunk `classes.dex` (and any
multidex `classesN.dex` outputs) that apktool packages. Add a `--debug`
flag to `py2apk build` that runs R8 with `--debug --no-tree-shaking
--no-minification` as a fast diagnostic escape hatch while keeping release
shrinking as the default.

Also generate a default keep rule for custom `android.view.View`
subclasses inflated from layouts, and stop `fetch_jars` from creating
unused dependency `.dex` sidecars. Harden mapping and dex output cleanup
and keep release shrinking as the default.

This delivers the requested `r8_jar` shrinker slice and extends
`r8-keep-rules`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: r8-keep-rules
- **Sequence**: 16
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/cli.py
- Py2APK/cli_build.py
- Py2APK/cli_fetch_jars.py
- Py2APK/r8_rules.py
- tests/test_cli.py
- tests/test_cli_build.py
- tests/test_jars.py
- tests/test_r8_rules.py
- README.md
- docs/interals.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/r8-jar/facts.md`](facts.md)
- **Execution Plan**: [`goals/r8-jar/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/r8-jar/goal.md)` or `[goal: r8-jar]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/r8-jar/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
