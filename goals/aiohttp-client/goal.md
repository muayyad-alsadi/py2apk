# Goal: Implement an aiohttp client on top of requests

## Goal Description

Make normal `aiohttp` client code compile, and run on the JVM and on
Android. The same file runs on CPython and prints the same:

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
`ClientTimeout`, `BasicAuth`, `FormData`, the client response class, and the
exceptions. A session keeps cookies, as in CPython. Every name in the module
exists in CPython `aiohttp` 3. So there is no module-level `get` or `post`:
use `aiohttp.request`, or a `ClientSession`.

Three small parts of the compiler are missing, and this goal adds them:

- `await` and `gather` on a class with `__await__`, for
  `await session.get(url)`.
- `asyncio.TimeoutError`, because `aiohttp` programs catch it.
- `StopAsyncIteration`, for a class with its own `__anext__`.

`requests` gets cookies, `auth=`, `files=`, and `proxies=` from the same
helpers.

### Threads

A request blocks one pool thread while it is open. The pool of `async-pool`
has 4 to 16 threads, so 16 requests can be open at one time, and the others
wait in the queue. This is enough for an app. All network code is in one
private function, so `async-suspend` can move it to an I/O pool, and
`async-nio` can replace it. No program changes.

### Other goals

All three goals that this one needs are done: `async-pool`,
`requests-client`, and `async-with`. Do this goal before `async-suspend`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: async-pool, requests-client, async-with
- **Sequence**: 24
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/types.py
- Py2APK/stdlib/asyncio.py
- Py2APK/stdlib/base64.py
- Py2APK/stdlib/requests.py
- Py2APK/stdlib/aiohttp.py
- templates/weather_builtin/src/__PACKAGE__/http_client.py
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
