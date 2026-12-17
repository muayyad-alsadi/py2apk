# Goal: Implement asyncio streams and open_connection

## Goal Description
Add asyncio.open_connection(host, port, ssl=None) and StreamReader/StreamWriter over asyncio-core, nio-transport, and ssl-engine. Support non-blocking TCP connect/read/write, optional TLS handshake via SSLContext, StreamReader.read(n) including -1/EOF, readexactly/readline/readuntil, StreamWriter.write/await drain/close/await wait_closed, and clear EOF/error/close propagation. It must work inside an async method started from a UI callback; no async main.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: asyncio-core, ssl-sockets, ssl-engine, tuple-results, optional-defaults, nio-transport
- **Sequence**: 30
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/asyncio.py
- Py2APK/stdlib_cache.py
- ty-stubs/java/nio/channels.pyi
- tests/test_asyncio_streams.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/asyncio-streams/facts.md`](facts.md)
- **Execution Plan**: [`goals/asyncio-streams/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/asyncio-streams/goal.md)` or `[goal: asyncio-streams]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/asyncio-streams/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
