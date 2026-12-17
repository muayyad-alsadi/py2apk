# Goal: Support async with and async context managers

## Goal Description
Implement Python async with lowering for async definitions: evaluate the manager once, await __aenter__ (or its returned Promise), bind the target, run the body with deterministic try/finally cleanup, and await __aexit__ with exception details. Support user classes exposing async def __aenter__/__aexit__, exception suppression, one or multiple items, and optional collections.abc.AsyncContextManager[T] metadata while preserving synchronous with behavior. This enables animation/loading helpers that always stop on success or failure.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: async-await-trivial
- **Sequence**: 32
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/exceptions.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/types.py
- Py2APK/stdlib/py2apk.py
- tests/test_async_with.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/async-with/facts.md`](facts.md)
- **Execution Plan**: [`goals/async-with/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/async-with/goal.md)` or `[goal: async-with]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/async-with/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
