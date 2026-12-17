# Goal: Prove callback-driven weather-like asyncio HTTP request

## Goal Description
Add end-to-end proof for a weather-like HTTPS request without an async main: a synchronous Android button/UI callback starts an async method; the method uses ssl.create_default_context(), urlparse, asyncio.open_connection, sends an HTTP/1.1 GET with str.encode('utf-8'), awaits drain, reads until EOF, parses the response with bytes.partition, decodes UTF-8, parses a typed weather payload with the existing dataclass from_json/Gson path, and updates UI/result state. Add local HTTP/TLS loopback integration tests and document the user pattern and remaining gaps.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: asyncio-streams, bytes-http-helpers, urllib-urlparse, ssl-sockets, optional-defaults
- **Sequence**: 31
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- tests/test_asyncio_http.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md
- README.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/asyncio-http-request/facts.md`](facts.md)
- **Execution Plan**: [`goals/asyncio-http-request/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/asyncio-http-request/goal.md)` or `[goal: asyncio-http-request]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/asyncio-http-request/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
