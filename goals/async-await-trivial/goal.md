# Goal: Await promises with async def

## Goal Description

Compile `async def` module functions and class methods and `await`
expressions in the typed subset. An async definition returns a
`py2apk.Promise` whose work runs on the shared daemon executor from
`promise-runtime`. Each async body lowers to a private body method so
`return`, exceptions, and `try`/`finally` stay correct. `await` waits for
a `py2apk.Promise` or a Java `Future` subtype and yields the unboxed or
cast result. Callers can assign a promise to a local (`p = fetch()`),
annotate `Promise[T]` (including `Promise[None]`) on locals and
parameters, launch tasks concurrently, and `await` inside expressions and
`try`/`except`/`finally`. `Future` results narrow through an annotated
assignment, `return`, call argument, or `typing.cast(...)`. Async
generators and `async for` stay out of scope for `async-await-advanced`.

This goal corresponds to the requested `async_await_trivial` slice and
depends on `promise-runtime`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: promise-runtime
- **Sequence**: 13
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/compiler.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/lambdas.py
- Py2APK/compiler_j/generators.py
- tests/test_async_await.py
- tests/_compile_helpers.py
- tests/test_cli_compile_generator.py
- tests/test_cli_compile_loop.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/async-await-trivial/facts.md`](facts.md)
- **Execution Plan**: [`goals/async-await-trivial/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/async-await-trivial/goal.md)` or `[goal: async-await-trivial]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/async-await-trivial/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
