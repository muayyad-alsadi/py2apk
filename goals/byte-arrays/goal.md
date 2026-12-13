# Goal: Lower bytes to byte[]

## Goal Description

`bytes` and a `b"..."` literal compile to a Java `byte[]` (`[B`).
Index reads mask `baload` with `sipush 255` + `iand` to keep Python's
`0..255` `int` range. `len(data)` and `if data:` work via `arraylength`.
Unsupported operations on `[B` (index store, slice, `for`, `==`/`!=`,
`+`, `bytearray`) fail at compile time instead of emitting broken JVM
bytecode or silent reference-identity bugs. `socket`, `byte-slice`,
`bytes-text`, `gzip-decompress`, and `urlopen` depend on this goal.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 1
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/compare.py
- Py2APK/compiler_j/loops.py
- tests/test_cli_compile_stdlib.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/byte-arrays/facts.md`](facts.md)
- **Execution Plan**: [`goals/byte-arrays/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/byte-arrays/goal.md)` or `[goal: byte-arrays]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/byte-arrays/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
