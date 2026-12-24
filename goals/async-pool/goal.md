# Goal: A fast async pool: ready threads, a ceiling, no deadlock

## Goal Description

Apps made with Py2APK must be fast on a small phone. Now each `async def`
call takes its own pool thread, the pool has no ceiling, and an `await`
holds a second thread. 100 chains of four calls used 338 threads.

**First rule: the UI thread is never blocked.** It only puts work in the
queue. No `async def` body runs there. `asyncio.run` on the UI thread
raises an error, because it would stop the app (ANR).

**The code breaks the rule "UI thread and thread pool" in
[AGENTS.md](../../AGENTS.md) now. This goal repairs each point:**

| The rule | Now | After this goal |
|---|---|---|
| No ANR | `asyncio.run` can block the UI thread | It raises an error there |
| Ready threads, not zero at start | Zero at start, and zero again after 60 free seconds | 4 threads start with the first class that has an `async def`, and they stay |
| A ceiling | None. 338 threads in a test | A hard 16, and then a queue |
| The ceiling makes no deadlock | No ceiling | Safe for `await`, `gather`, `create_task`, `async for`, and a `Lock` that its holder releases. Not safe when 16 tasks wait for a signal or a Java `Future` in our queue, or never end |

After this goal:

1. The pool has the shape of Apache httpd prefork. Normal requests go to a
   thread that is ready.
2. Four threads are always ready. In a burst, the pool grows to 16. After
   the burst, it shrinks to 4, and never to zero.
3. 16 is a hard ceiling. More tasks wait in a queue. Nothing goes above it.
4. An `await` does not lock the pool. A thread that must wait takes that
   task out of the queue and runs it itself. This is safe also with a
   ceiling of 1.
5. `async for` over an async generator uses no queue and no second thread.
6. `await super().m()`, `super().m() + 1`, and `await` of an inherited
   method compile.
7. An error in a task that nobody awaits is printed, and not lost.

The last row of the table needs a second goal: `await` gives its thread
back. [facts.md](facts.md#what-this-goal-does-not-solve) has the test. Do
not add `asyncio.Event`, `Queue`, or `Condition` before that goal.

```python
def on_click(self) -> None:                 # UI thread
    self.load()                             # to the queue, returns at once

async def load(self) -> None:               # pool thread
    page = await fetch_json(url)            # the same pool thread
    both = await asyncio.gather(a(), b())   # ready threads, or the queue
    self.runOnUiThread(lambda: self.show(page))
```

Three kinds of program change:

- `asyncio.run` on the UI thread raises an error. No template does this.
- `asyncio.run` inside an `async def` raises an error, as in CPython.
- 16 or more tasks that wait for a signal from a queued task now lock:
  `Semaphore(0)`, a `Lock` that another task releases, a `Promise`
  completed by hand, or a Java `Future`. `async-suspend` repairs all but
  the raw Java calls.

| Android 35 emulator | Now | This goal, tested with a ceiling of 8 |
|---|---|---|
| One `await` of a small function | 47.6 µs | 0.35 µs |
| Pool threads, 10 chains | 41 | 8 |
| Pool threads, 100 chains | 338 | 8 |
| UI thread, to start 100 tasks | 20 to 30 ms | under 2 ms |

The price: 16 requests are open at one time, and the others wait.

This also prepares `java.nio`. Later, one thread waits in `select` for all
sockets, and these ready threads do the work. [facts.md](facts.md) has the
design, the deadlock tests, and what is missing for `java.nio`.

This goal needs `compiler-rebuild-stamp`: without it, a new caller meets
an old `.j` file with no `m$direct`. `aiohttp-client` needs this goal.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: compiler-rebuild-stamp
- **Sequence**: 21
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/comprehensions.py
- Py2APK/compiler_j/generators.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/loops.py
- Py2APK/compiler_j/module.py
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib/asyncio.py
- tests/idioms/await_chain.py
- tests/test_async_await.py
- tests/test_async_generators.py
- tests/test_async_runtime.py
- docs/asyncio-threads.md
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/async-pool/facts.md`](facts.md)
- **Execution Plan**: [`goals/async-pool/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/async-pool/goal.md)` or `[goal: async-pool]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/async-pool/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
