# Goal: Add non-blocking Java NIO transport for asyncio

## Goal Description
Add the internal NIO transport layer needed by a selector-backed asyncio runtime: java.nio.channels.SocketChannel (and ServerSocketChannel for later servers), Selector, SelectionKey, and ByteBuffer helpers, plus runtime catalog rows and ty-stubs. Use API-1 NIO classes because AsynchronousSocketChannel and AsynchronousChannelGroup start at Android API 26 while templates use minSdk 23. Provide non-blocking connect/read/write, readiness registration, cross-thread selector wakeup, and safe bytes/ByteBuffer copies. Keep user-facing Python API out of this goal.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 22
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/_asyncio_nio.py
- Py2APK/stdlib_cache.py
- ty-stubs/java/nio.pyi
- ty-stubs/java/nio/channels.pyi
- tests/test_asyncio_nio.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/nio-transport/facts.md`](facts.md)
- **Execution Plan**: [`goals/nio-transport/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/nio-transport/goal.md)` or `[goal: nio-transport]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/nio-transport/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
