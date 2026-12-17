# Goal: Add non-blocking TLS with javax.net.ssl.SSLEngine

## Goal Description
Add a non-blocking TLS engine helper over SSLEngine and ByteBuffer for selector-based asyncio streams. Wrap/unwrap TLS records, complete the client handshake with SNI and the same trust/hostname policy as ssl-sockets, handle buffer growth/overflow and close_notify, and expose a stream-friendly state machine without blocking the selector thread.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: nio-transport, ssl-sockets
- **Sequence**: 27
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/_ssl_engine.py
- Py2APK/stdlib/ssl.py
- Py2APK/stdlib_cache.py
- tests/test_ssl_engine.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/ssl-engine/facts.md`](facts.md)
- **Execution Plan**: [`goals/ssl-engine/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/ssl-engine/goal.md)` or `[goal: ssl-engine]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/ssl-engine/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
