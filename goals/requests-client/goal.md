# Goal: Implement simple requests HTTP client over HttpURLConnection

## Goal Description

Ship a packaged `Py2APK/stdlib/requests.py` module backed by
`java.net.HttpURLConnection` so simple `import requests` calls compile
and run on the JVM and Android without third-party JARs.

Support module-level `request`, `get`, `post`, `put`, `delete`, `head`,
`patch`, and `options` with `params`, `data`, `json`, `headers`,
`timeout`, and `allow_redirects`. Return a `Response` with
`status_code`, `reason`, `ok`, `url`, `headers`, `content`, `text`,
`json()`, `raise_for_status()`, `close()`, and sync context manager
support (`__enter__`/`__exit__`).
Provide `RequestException`, `HTTPError`, `ConnectionError`, and
`Timeout` exceptions.

Extend `Py2APK/stdlib_cache.py` and `ty-stubs/java/net.pyi` with the
API-1-safe `URLConnection`, `HttpURLConnection`, and `OutputStream`
methods required for non-GET methods, request bodies, and error streams.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 22
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/requests.py
- Py2APK/stdlib_cache.py
- ty-stubs/java/net.pyi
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
