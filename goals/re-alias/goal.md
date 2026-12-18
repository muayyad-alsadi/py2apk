# Goal: Map Python re onto java.util.regex

## Goal Description

Ship a conservative Python `re` implementation over `java.util.regex`
with the documented semantic corrections: Python anchors map `match` to
`lookingAt`, `search` to `find`, and `fullmatch` to `matches`;
replacement strings translate Python `\1`/`\g<name>` to Java `$1`/`${name}`;
named groups `(?P<name>...)` (including underscores, which Java regex
rejects) map through synthetic Java group names; Unicode `\d` uses
`UNICODE_CHARACTER_CLASS`; `sub` supports arbitrary `count` via
`StringBuffer` `appendReplacement`/`appendTail` (Android API 1+); `split`
preserves captured groups; return an immutable `Match` wrapper instead of
exposing stateful `Matcher`; provide `findall`, `finditer`, `Match.expand`,
single-letter flag aliases (`I`/`M`/`S`/`U`/`A`/`L`/`X`), `endpos`, and
`escape` via `Pattern.quote`. Enable `T | None` nullable reference
annotations and `return None` for reference return types in `compiler_j`
so `Py2APK/stdlib/re.py` and callers pass `ty` (`just check`) cleanly.

This is a top-5 priority goal from `docs/not-covered.md` and `ROADMAP.md`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: function-defaults
- **Sequence**: 21
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/module.py
- Py2APK/stdlib/re.py
- Py2APK/stdlib_cache.py
- ty-stubs/java/lang.pyi
- ty-stubs/java/util/regex.pyi
- tests/test_re_stdlib.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/re-alias/facts.md`](facts.md)
- **Execution Plan**: [`goals/re-alias/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/re-alias/goal.md)` or `[goal: re-alias]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/re-alias/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
