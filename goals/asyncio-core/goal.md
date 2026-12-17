# Goal: Add callback-friendly asyncio runtime and background event loop

## Goal Description
Ship Py2APK/stdlib/asyncio.py core for callback-driven apps: lazily start a daemon background selector event loop, provide get_running_loop/get_event_loop, sleep/timers, create_task/ensure_future for Promise values, gather in a supported list/task form, call_soon_threadsafe/run_coroutine_threadsafe equivalents, cancellation, and error settlement through Promise. A synchronous UI button callback calls an async method without blocking the UI thread and updates UI after await; do not require async def main or asyncio.run as the entry contract.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: promise-runtime, async-await-advanced, nio-transport
- **Sequence**: 29
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/asyncio.py
- Py2APK/stdlib/py2apk.py
- Py2APK/compiler_j/module.py
- Py2APK/stdlib_cache.py
- tests/test_asyncio_core.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/asyncio-core/facts.md`](facts.md)
- **Execution Plan**: [`goals/asyncio-core/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/asyncio-core/goal.md)` or `[goal: asyncio-core]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/asyncio-core/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
