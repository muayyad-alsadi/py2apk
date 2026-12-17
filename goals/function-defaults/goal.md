# Goal: Support default parameter values on functions and methods

## Goal Description

Support trailing literal default parameter values on project functions,
methods, constructors, generators, and context-manager callables. Record
defaults once in `_MethodSignature` metadata and fill omitted positional or
keyword arguments at project call sites. Wire
`urllib.request.urlopen(url, timeout=...)` as the first consumer: add a
`timeout: int = 0` parameter in milliseconds that sets connect and read
timeouts on `HttpURLConnection`, with 0 meaning no timeout.

This is a top-5 priority goal from `docs/not-covered.md` and `ROADMAP.md`.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 18
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/base.py
- Py2APK/stdlib/urllib/request.py
- Py2APK/stdlib_cache.py
- ty-stubs/java/net.pyi
- tests/test_function_defaults.py
- tests/test_urlopen.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/function-defaults/facts.md`](facts.md)
- **Execution Plan**: [`goals/function-defaults/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/function-defaults/goal.md)` or `[goal: function-defaults]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/function-defaults/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
