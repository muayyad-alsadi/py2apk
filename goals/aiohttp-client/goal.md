# Goal: Implement trivial aiohttp client requests and async with

## Goal Description

Enable trivial `aiohttp` client usage (`aiohttp.request`, `aiohttp.get`,
and `aiohttp.post`) in Py2APK so patterns like:

```python
async with aiohttp.request("GET", "https://httpbin.org", params={"q": "test"}) as resp:
    data = await resp.json()
    print("GET:", data["args"])

async with aiohttp.request("POST", "https://httpbin.org", json={"key": "value"}) as resp:
    result = await resp.json()
    print("POST:", result["json"])
```

compile and run on the JVM and Android with matching output on CPython.

To support this cleanly, implement two parts:

1. Lower `async with` (`ast.AsyncWith`) in `Py2APK/compiler_j` using
   `__aenter__` and `__aexit__` awaited inside `async def` (with proper
   cleanup on normal exit, exceptions, and early exits, and rejection
   outside `async def`).
2. Ship a packaged `Py2APK/stdlib/aiohttp.py` module providing
   `request`, `get`, `post`, and `ClientResponse` (`status`, `reason`,
   `url`, `headers`, `await resp.read()`, `await resp.text()`,
   `await resp.json()`, `await resp.release()`, `close()`,
   `raise_for_status()`), running on Py2APK's thread-backed `asyncio`
   runtime over the `HttpURLConnection` transport established by
   `requests-client`.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: requests-client
- **Sequence**: 23
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/exceptions.py
- Py2APK/compiler_j/generators.py
- Py2APK/compiler_j/lambdas.py
- Py2APK/cli_compile.py
- Py2APK/stdlib/aiohttp.py
- tests/test_async_await.py
- tests/test_async_generators.py
- tests/test_aiohttp.py
- docs/covered.md
- docs/not-covered.md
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
