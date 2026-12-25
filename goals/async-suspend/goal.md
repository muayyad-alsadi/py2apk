# Goal: `await` gives its thread back (challenging)

> **Difficulty: challenging.** The generators already have the state
> machine, and a form written by hand ran on the JVM and on Android. Two
> parts stay hard: a task that continues on another thread at the wrong
> moment, and a pause in `finally`. Do Phase 1 first.
> See [What is hard](facts.md#what-is-hard).

## Goal Description

Now a task that waits keeps its thread. After this goal, a task that waits
keeps only an object in memory.

```python
async def foo(url: str) -> int:
    await asyncio.sleep(1.0)     # the thread is free here
    page = await fetch(url)      # and each time that fetch waits for a task
    return len(page)
```

Android has no coroutines and no instruction that pauses a method. So the
compiler cuts each `async def` into pieces. It saves the locals in fields
and returns. When the result is there, it jumps to the next piece. Kotlin
does the same for `suspend`, and our compiler does it for `yield`.

Here a processor of `ast-passes` puts each `await` in a statement of its
own, and the code of the generators makes the pieces. A call that does not
wait stays as fast as now: it runs on the thread of the caller, with no
queue.

What we get:

- The ceiling of the pool cannot lead to a deadlock when tasks wait for a
  signal, or sleep in a loop that never ends. A raw Java `Future` still
  keeps its thread.
- A long `asyncio.sleep` costs no thread.
- `Event`, `Condition`, `Queue`, `task.cancel()`, `wait_for`, `timeout`,
  `TaskGroup`, and `to_thread`. They need the pause, and they are small when
  it is there, so they are part of this goal.
- 64 requests can be open at one time, and not 16. Calls that block get
  their own I/O pool.
- A long loop in an `async def` gives other tasks a turn after 10 ms, if the
  check is cheap enough.
- `async-nio` becomes possible.

This goal needs `async-pool`, `ast-passes`, `async-with`, and
`generator-try-except`, which are done. It also needs `aiohttp-client`: both
change the same files, and its tests protect this change.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: async-pool, ast-passes, async-with, generator-try-except, aiohttp-client
- **Sequence**: 25
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/await_suspend.py
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/comprehensions.py
- Py2APK/compiler_j/exceptions.py
- Py2APK/compiler_j/generators.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/loops.py
- Py2APK/compiler_j/module.py
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib/asyncio.py
- Py2APK/stdlib/aiohttp.py
- tests/idioms/await_suspend.py
- tests/idioms/asyncio_tasks.py
- tests/test_aiohttp.py
- tests/test_ast_passes.py
- tests/test_async_await.py
- tests/test_async_generators.py
- tests/test_async_runtime.py
- docs/ast-passes.md
- docs/asyncio-threads.md
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/async-suspend/facts.md`](facts.md)
- **Execution Plan**: [`goals/async-suspend/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/async-suspend/goal.md)` or `[goal: async-suspend]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/async-suspend/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
