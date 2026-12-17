# Goal: Add Promise and shared executor runtime

## Goal Description

Add the `py2apk` runtime pieces that `async def` and `await` need. A
`Promise` value wraps a result or a failure and can be awaited by one or
more waiters. A shared background daemon executor runs generated async
tasks without blocking JVM exit. Module-level helpers `resolved` and
`rejected` return settled promises directly. The runtime also emits the
small `py2apk/AsyncIterator` and `py2apk/AsyncIterable` interface classes
that `async-await-advanced` uses.

The runtime lives in `Py2APK/stdlib/py2apk.py` and is compiled by the
existing stdlib cache, with a small static-holder intrinsic in
`Py2APK/compiler_j/module.py` (following `_compile_chr_intrinsic`).
Needed API-1 Java concurrent classes, method descriptors, and interface
relations are added to `Py2APK/stdlib_cache.py` and the `ty-stubs` tree.
Primitive call arguments are boxed when a callee parameter is
`java.lang.Object`, so `Promise.complete(1)` and `resolved(1)` work from
Python source.

This is the intermediate runtime goal for `async-await-trivial` and
`async-await-advanced`.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 12
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib_cache.py
- Py2APK/stdlib/calendar.py
- Py2APK/stdlib/fnmatch.py
- Py2APK/stdlib/urllib/parse.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/calls.py
- Py2APK/cli_compile.py
- ty-stubs/java/lang.pyi
- ty-stubs/java/util/concurrent/__init__.pyi
- ty-stubs/java/util/concurrent/atomic.pyi
- tests/test_async_runtime.py
- tests/_compile_helpers.py
- tests/test_jars.py
- templates/helloworld/src/com/example/helloworld/MainActivity.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/promise-runtime/facts.md`](facts.md)
- **Execution Plan**: [`goals/promise-runtime/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/promise-runtime/goal.md)` or `[goal: promise-runtime]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/promise-runtime/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
