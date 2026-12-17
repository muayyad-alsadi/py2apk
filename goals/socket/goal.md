# Goal: Hook import _socket onto java.net

## Goal Description

`Py2APK/stdlib/_socket.py` is the `import _socket` hook. It calls
`java.net.InetAddress` and `java.net.Socket`. `Py2APK/stdlib/socket.py`
overrides the host CPython wrapper. `ssl` stays a later `_ssl` goal.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: byte-arrays, module-constants
- **Sequence**: 3
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/_socket.py
- Py2APK/stdlib/socket.py
- Py2APK/stdlib_cache.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/calls.py
- ty-stubs/java/io.pyi
- ty-stubs/java/net.pyi
- tests/test_cli_compile_stdlib.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/socket/facts.md`](facts.md)
- **Execution Plan**: [`goals/socket/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/socket/goal.md)` or `[goal: socket]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/socket/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
