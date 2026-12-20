# Goal: Implement simple requests HTTP client over HttpURLConnection

## Goal Description

Ship a packaged `requests` module backed by `java.net.HttpURLConnection`.
After this goal, a normal `import requests` program compiles, and runs on
the JVM and on Android, with no third-party JAR.

**Calls.** `request`, `get`, `post`, `put`, `patch`, `delete`, `head`,
and `options`, with `params`, `data`, `json`, `headers`, `timeout`, and
`allow_redirects`. `head` does not follow redirects by default, as in
CPython.

**`Response`.** `status_code`, `reason`, `ok`, `url`, `headers`,
`history`, `content`, `encoding`, `text`, `json()`,
`raise_for_status()`, `close()`, and `with`.

**`Session`.** `Session()` takes no argument, as in CPython. Default
headers are set with `session.headers.update({...})`.

**Exceptions.** The usual names work from `requests` and from
`requests.exceptions`: `RequestException`, `HTTPError`,
`ConnectionError`, `SSLError`, `Timeout`, `ConnectTimeout`,
`ReadTimeout`, `TooManyRedirects`, `InvalidURL`, `MissingSchema`,
`InvalidSchema`, and `JSONDecodeError`.

**Same result on both platforms.** OpenJDK and Android follow redirects
in different ways, and neither one goes from `http` to `https`. So
`requests` follows redirects itself. OpenJDK can also send one `POST`
two times. `requests` prevents that.

`patch` works on Android. OpenJDK refuses the method, so on the JVM
`patch` raises `RequestException`.

**It blocks.** A call keeps its thread until the answer is there, as in
CPython `requests`. `HttpURLConnection` has no non-blocking mode. We do
not use `java.nio` here, and we do not write HTTP on sockets, as the
weather template does. [facts.md](facts.md) gives the reasons.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 22
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/requests.py
- Py2APK/stdlib/requests/exceptions.py
- Py2APK/stdlib_cache.py
- Py2APK/compiler_j/base.py
- pyproject.toml
- ty-stubs/java/net.pyi
- ty-stubs/requests/__init__.pyi
- ty-stubs/requests/exceptions.pyi
- tests/test_requests.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/requests-client/facts.md`](facts.md)
- **Execution Plan**: [`goals/requests-client/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/requests-client/goal.md)` or `[goal: requests-client]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/requests-client/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
