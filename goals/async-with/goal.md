# Goal: Compile async with, and add asyncio.Lock, Semaphore, and BoundedSemaphore

## Goal Description

Compile `async with` in `Py2APK/compiler_j`, for any class with an async
`__aenter__` and `__aexit__`. The cleanup runs one time on each way out:
the end of the block, an error, `return`, `break`, and `continue`.

```python
async def save(lock: asyncio.Lock, log: Log) -> None:
    async with lock, log.open() as out:
        await out.write("done")
```

The goal has three parts:

1. Repair three faults of the sync `with` (plus full 3-parameter
   validation in `_emit_exit`, fixing `as`-target type inference in
   `infer.py`, and supporting `type[BaseException] | None` in both
   annotation readers). One test table checks the sync and async forms.
2. Compile `async with`, with one or more items, as a processor in
   `Py2APK/compiler_j/passes/statements.py`. It lowers the block to
   `try`/`except`/`finally` with `await` and two small writer intrinsics
   for void-safe exit truthiness and first-argument class/error passing.
3. Add `asyncio.Lock`, `asyncio.Semaphore`, `asyncio.BoundedSemaphore`,
   and async `__aenter__`/`__aexit__` on `contextlib.nullcontext`.

### This is not a real asyncio, and we know it

Our `asyncio` has no event loop. Each `async def` call takes a real,
expensive thread, and `await` blocks it. This goal keeps that design:

- **Why not `java.nio.channels.Selector`?** Android cannot pause a method
  at an `await` and continue it later. The compiler must make a state
  machine for that, and ours does not yet. Most threads wait in
  `await`, not in a socket, so `Selector` alone does not help much.
- **Why not virtual threads?** Android does not have them, up to API 36.
- **What it means here:** `__aenter__` and `__aexit__` each use one more
  thread while they run. The goal `async-pool` removes unbounded thread
  growth. A task that waits for a `Lock` keeps its thread in both cases.

[docs/asyncio-threads.md](../../docs/asyncio-threads.md) has the full
reasons.

`aiohttp-client` and `async-suspend` need this goal. This goal needs
`ast-passes`, `generator-try-except`, `closures` (all already
implemented), and `try-loop-local-reset` (to prevent locals born inside
`async with` from resetting in loops).

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: ast-passes, generator-try-except, closures, try-loop-local-reset
- **Sequence**: 23
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/statements.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/exceptions.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/infer.py
- Py2APK/stdlib_cache.py
- ty-stubs/java/util/concurrent/__init__.pyi
- Py2APK/stdlib/asyncio.py
- Py2APK/stdlib/contextlib.py
- tests/_compile_helpers.py
- tests/idioms/async_with.py
- tests/test_ast_passes.py
- tests/test_async_await.py
- tests/test_async_generators.py
- tests/test_cli_compile_try.py
- tests/test_try_exits.py
- docs/ast-passes.md
- docs/covered.md
- docs/not-covered.md
- docs/asyncio-threads.md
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

## Cleanup After Implementation
- **Workspace artifacts**: delete build and cache output created by this goal (`dist/`, `bin/`, `sila`, `.cache/`, coverage and profile dumps, `*.test`) before certification; these are gitignored and must not outlive the work.
- **Temp state**: remove goal-specific temp stores, fixtures, worktrees, and home/XDG sandboxes; no wildcard deletes, remove only what this goal created.
- **Verify**: `sila clean --repo --dry-run` reports nothing attributable to this goal, and `git status` stays clean.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/async-with/goal.md)` or `[goal: async-with]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/async-with/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
