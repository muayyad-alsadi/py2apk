# Goal: Add contextlib.asynccontextmanager and aclosing

## Goal Description
Extend packaged Py2APK/stdlib/contextlib.py with @asynccontextmanager and aclosing for async resources. An async generator decorated with @asynccontextmanager yields once and exposes async with lifecycle: code before yield awaits __aenter__, code after yield (including finally) awaits __aexit__. aclosing closes an async generator/context object on exit. This gives callback-driven weather/animation code a concise start/stop helper after async-with and async-await-advanced.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: async-with, async-await-advanced
- **Sequence**: 33
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/contextlib.py
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/generators.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/types.py
- tests/test_asynccontextmanager.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/asynccontextmanager/facts.md`](facts.md)
- **Execution Plan**: [`goals/asynccontextmanager/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/asynccontextmanager/goal.md)` or `[goal: asynccontextmanager]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/asynccontextmanager/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
