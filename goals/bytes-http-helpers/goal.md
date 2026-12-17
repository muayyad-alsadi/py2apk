# Goal: Add UTF-8 str.encode and bytes search/partition helpers

## Goal Description
Add missing text/bytes operations used by raw HTTP request/response code: str.encode('utf-8') -> bytes (UTF-8 strict, compatible with accepted encoding aliases), bytes.find(needle) and bytes.partition(separator) with tuple-results integration, and any small byte-search/prefix helpers required by the HTTP proof. Reject unsupported encodings, mutable bytearray, and ambiguous signatures.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: tuple-results
- **Sequence**: 24
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/expr.py
- Py2APK/stdlib/py2apk.py
- tests/test_bytes_http_helpers.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/bytes-http-helpers/facts.md`](facts.md)
- **Execution Plan**: [`goals/bytes-http-helpers/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/bytes-http-helpers/goal.md)` or `[goal: bytes-http-helpers]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/bytes-http-helpers/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
