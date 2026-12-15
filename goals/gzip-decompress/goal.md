# Goal: Decompress and compress gzip bytes

## Goal Description
Ship `Py2APK/stdlib/gzip.py` with `gzip.decompress(data: bytes) -> bytes` via `java.util.zip.GZIPInputStream` and `gzip.compress(data: bytes) -> bytes` via `java.util.zip.GZIPOutputStream`. Update `Py2APK/stdlib_cache.py` and `ty-stubs/` so stdlib caching and `just check` pass.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: byte-arrays
- **Sequence**: 9
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/gzip.py
- Py2APK/stdlib_cache.py
- ty-stubs/java/io.pyi
- ty-stubs/java/util/zip.pyi
- tests/test_cli_compile_stdlib.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/gzip-decompress/facts.md`](facts.md)
- **Execution Plan**: [`goals/gzip-decompress/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/gzip-decompress/goal.md)` or `[goal: gzip-decompress]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/gzip-decompress/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
