# Goal: Make `KeyError`, `LookupError`, and exception messages match CPython

## Goal Description
`generator-close` (`8a2b216`) already added `py2apk.KeyError`, so
`raise KeyError("m")` compiles today, but `str(e)` prints `m` instead of `'m'`,
`KeyError(42)` / `KeyError("a", 2)` fail to compile, `KeyError(None)` prints
empty text, `except RuntimeError` wrongly catches `KeyError`, `LookupError` is
unknown, `KeyError` subclasses hardcode `message: str = ''`, and `StopIteration`
lacks a 1-arg message constructor. This goal brings `KeyError` (0/1/multi-arg,
any key type, `e.args`, `repr(e)`), `LookupError` (catching `KeyError` and
`IndexError`), `KeyError` subclasses, `StopIteration(msg)`, and non-`str`
1-arg mapped exceptions (`ValueError(3)`) into CPython parity.

## Dependencies & Execution Order
- **Mode**: Dependent (prerequisite `generator-close` is already delivered;
  do not run in parallel with `builtin-next` if editing `builtins.py`)
- **Depends On**: generator-close
- **Sequence**: 36
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/stdlib/py2apk.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/exceptions.py
- Py2APK/compiler_j/calls.py
- Py2APK/stdlib_cache.py
- tests/_compile_helpers.py
- tests/idioms/exceptions.py
- tests/test_cli_compile_try.py
- tests/test_requests.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/keyerror-message/facts.md`](facts.md)
- **Execution Plan**: [`goals/keyerror-message/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Cleanup After Implementation
- **Workspace artifacts**: delete build and cache output created by this goal (`.py2apk/jasmin-baseline.json`, `dist/`, `bin/`, `sila`, `.cache/`, coverage and profile dumps, `*.test`) before certification; these are gitignored and must not outlive the work.
- **Temp state**: remove goal-specific temp stores, fixtures, worktrees, and home/XDG sandboxes; no wildcard deletes, remove only what this goal created.
- **Verify**: `sila clean --repo --dry-run` reports nothing attributable to this goal, and `git status` stays clean.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/keyerror-message/goal.md)` or `[goal: keyerror-message]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/keyerror-message/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
