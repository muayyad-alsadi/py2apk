# Goal: Ship ssl context and blocking TLS sockets

## Goal Description
Add packaged _ssl and ssl modules over javax.net.ssl for HTTPS: ssl.create_default_context() returning SSLContext with system trust and strict certificate/hostname verification, SSLContext.wrap_socket(sock, server_hostname) returning a TLS socket compatible with the socket goal, TLS/protocol constants, and SSLError. Support blocking SSLSocketFactory/SSLSocket handshake, SNI/hostname verification, graceful close, and API-1/minSdk-23 compatible hostname checks.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: socket, super-init
- **Sequence**: 26
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/_ssl.py
- Py2APK/stdlib/ssl.py
- Py2APK/stdlib_cache.py
- ty-stubs/javax/net/ssl.pyi
- tests/test_ssl.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/ssl-sockets/facts.md`](facts.md)
- **Execution Plan**: [`goals/ssl-sockets/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/ssl-sockets/goal.md)` or `[goal: ssl-sockets]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/ssl-sockets/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
