# Goal: Generate R8 keep rules from the Android manifest

## Goal Description

Add deterministic R8 keep-rule generation for Py2APK projects. Parse the
project `AndroidManifest.xml` with `defusedxml` and the Android XML namespace.
Find every class that Android creates through reflection: application
attributes `android:name`, `android:backupAgent`, `android:appComponentFactory`,
and `android:manageSpaceActivity`; `activity`, `service`, `receiver`, and
`provider` `android:name` values; and `activity-alias` `android:targetActivity`
values only. Resolve relative names against the manifest package. Validate
ASCII Java binary names. Write sorted unique `-keep class <name> { *; }` rules
to `.py2apk/r8.pro`. Append an optional root `proguard-rules.pro` file verbatim.
Do not change the build command. This is the intermediate goal for `r8-jar`.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 15
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/r8_rules.py
- tests/test_r8_rules.py
- docs/interals.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/r8-keep-rules/facts.md`](facts.md)
- **Execution Plan**: [`goals/r8-keep-rules/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/r8-keep-rules/goal.md)` or `[goal: r8-keep-rules]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/r8-keep-rules/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
