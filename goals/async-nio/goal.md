# Goal: Non-blocking network with one `select` thread

## Goal Description

Use `java.nio.channels.Selector` for the network. One thread waits for all
sockets. The pool threads run only code that has work to do.

```python
pages = await asyncio.gather(*(fetch(url) for url in urls))
# 100 open connections, one select thread, not more than 16 pool threads
```

## What Success Means

The number of threads is small, and stays the same when the number of open
connections grows. A usual screen of 20 items opens 100 images at one time.
The reason and the numbers of now are in "The objective: few threads, many
connections" in [docs/asyncio-threads.md](../../docs/asyncio-threads.md).

| Open connections | Threads now | Threads after this goal |
|---|---|---|
| 20 | 37 | not more than 22 |
| 100 | 81, and only 64 are open | the same as for 20 |
| 500 | 81, and only 64 are open | the same as for 20 |

22 is: 16 pool, 4 ready I/O threads, one timer, and one `select`. The
microseconds of one `await` are not a measure of this goal.

The order of the work:

1. `asyncio.open_connection` on the `Selector`, with TLS. Then
   `templates/weather_builtin` is non-blocking with no change of its code.
2. An HTTP client on these streams, for `aiohttp`. It replaces `_exchange`,
   the one private function in `aiohttp.py` that uses the network.
3. What needs a long connection: a body that is read in pieces, and
   `ws_connect`.

After `async-suspend`, 64 requests can be open at one time, each with a
thread of the I/O pool. After this goal, the limit is a number of
connections, and not a number of threads.

`requests` and `urlopen` still block, as in CPython.

This goal needs `async-suspend`. Without it, `Selector` does not help.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: async-suspend, aiohttp-client
- **Sequence**: 26
- **Shape**: ship
- **Tier**: nice-to-have
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/asyncio.py
- Py2APK/stdlib/ssl.py
- Py2APK/stdlib/aiohttp.py
- Py2APK/stdlib_cache.py
- tests/test_asyncio_streams.py
- tests/test_aiohttp.py
- docs/asyncio-threads.md
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/async-nio/facts.md`](facts.md)
- **Execution Plan**: [`goals/async-nio/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/async-nio/goal.md)` or `[goal: async-nio]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/async-nio/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
