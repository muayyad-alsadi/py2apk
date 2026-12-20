# Goal: Implement an aiohttp client on top of requests

## Goal Description

Make normal `aiohttp` client code compile, and run on the JVM and on
Android. The same file runs on CPython with the same result:

```python
async with aiohttp.request("GET", "https://httpbin.org/get", params={"q": "test"}) as resp:
    data = await resp.json()
    print("GET:", data["args"])

async with aiohttp.ClientSession() as session:
    async with session.post("https://httpbin.org/post", json={"key": "value"}) as resp:
        result = await resp.json()
        print("POST:", result["json"])
    resp = await session.get("https://httpbin.org/get")
    print(resp.status)
```

Ship `Py2APK/stdlib/aiohttp.py` with `request`, `ClientSession`,
`ClientTimeout`, the client response class, and the exceptions. Every name in the
module exists in CPython `aiohttp` 3. So there is no module-level `get`
or `post`: use `aiohttp.request`, or a `ClientSession`.

Also make `asyncio.TimeoutError` a name for `TimeoutError`, because
`aiohttp` programs catch it.

### This is not a real asyncio, and we know it

Our `asyncio` has no event loop. Each `async def` call takes a real
thread, and `await` blocks it. Real threads are expensive: 100 requests
at one time used 428 threads in a test. We choose this for now:

- **Why not `java.nio.channels.Selector`?** Android has it. But Android
  cannot pause a method at an `await` and continue it later. It has no
  coroutines, and Dalvik bytecode has no instruction for it.
  Three of the four threads of a request wait in `await`, not in the
  socket, so `Selector` alone removes only one of four. A real event loop
  needs `await` as a state machine in the compiler, as Kotlin has for
  `suspend`. It also needs non-blocking TLS, DNS, and HTTP, because
  `HttpURLConnection` always blocks. That is its own goal. It is possible
  on Android, and the facts have a tested example in smali.
- **Why not virtual threads?** They fit best: the same test used 33
  threads, with only the pool replaced. But Android does not have them,
  up to API 36.
- **Why is it good enough?** An app sends a few requests at one time.
  The names are those of CPython, so programs do not change when we
  change the inside.

The goal `async-pool` repairs the cost: four ready threads, a ceiling of
16, and a queue. This goal needs it, so requests cannot make threads
without a limit.

[facts.md](facts.md#why-our-asyncio-uses-real-threads) has the numbers,
the options, and when to decide again.

### Other goals

This goal needs three other goals:

- `async-pool` gives the ready threads. The user decided on 2026-12-20
  that it is required: a request must not make its own thread.
- `requests-client` gives the HTTP code.
- `async-with` gives the `async with` statement and `asyncio.Semaphore`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: async-pool, requests-client, async-with
- **Sequence**: 24
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/async_await.py
- Py2APK/stdlib/asyncio.py
- Py2APK/stdlib/requests.py
- Py2APK/stdlib/aiohttp.py
- ty-stubs/aiohttp.pyi
- tests/_compile_helpers.py
- tests/test_async_await.py
- tests/test_requests.py
- tests/test_aiohttp.py
- docs/covered.md
- docs/not-covered.md
- docs/asyncio-threads.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/aiohttp-client/facts.md`](facts.md)
- **Execution Plan**: [`goals/aiohttp-client/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/aiohttp-client/goal.md)` or `[goal: aiohttp-client]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/aiohttp-client/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
