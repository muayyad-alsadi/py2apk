# Goal: Lower async generators and async for

## Goal Description

Extend `async-await-trivial` with async generators, `async for`, and
`anext()`. An `async def` containing `yield` compiles to a synthetic
async-iterator class (`$agen$N`) whose `__anext__` schedules one state
machine step on the shared daemon executor and returns a `py2apk.Promise`.
Concurrent `__anext__` calls fail deterministically with an
`IllegalStateException` Promise instead of racing the state machine.
`async for` awaits each `__anext__` inside an async definition (over
synthetic async generators, user classes with `__aiter__`/`__anext__`,
and `AsyncIterator[T]`/`AsyncIterable[T]` annotations), stops cleanly on
`java.util.NoSuchElementException`, and supports `break`, `continue`, and
`else` like synchronous `for`. Also fix the existing synchronous generator
`java/lang/NoSuchElementException` typo so both iterator paths use
`java/util/NoSuchElementException`.

This goal corresponds to the requested `async_await_advanced` slice.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: promise-runtime, async-await-trivial
- **Sequence**: 14
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/generators.py
- Py2APK/compiler_j/loops.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/module.py
- tests/test_async_generators.py
- tests/_compile_helpers.py
- tests/test_cli_compile_generator.py
- tests/test_cli_compile_stdlib.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/async-await-advanced/facts.md`](facts.md)
- **Execution Plan**: [`goals/async-await-advanced/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed an `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/async-await-advanced/goal.md)` or `[goal: async-await-advanced]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/async-await-advanced/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
