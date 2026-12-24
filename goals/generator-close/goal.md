# Goal: Support generator `close()`, `aclose()`, `throw()`, and loop cleanup

## Goal Description

Support explicit `gen.close()`, `gen.throw(exc)`, `await agen.aclose()`,
`contextlib.closing(gen())`, and `contextlib.aclosing(agen())`, plus
automatic cleanup on early exit (`break`, `return`, or exception) from a
`for` or `async for` loop over a **temporary** generator (matching
CPython, where a named generator `g` stays paused after `break` and can
be resumed). Also fixes the silent bug where `KeyError` and
`StopIteration` share `java.util.NoSuchElementException` and end
generator `for` loops cleanly instead of propagating `KeyError`.

`close()`, `aclose()`, and `throw(exc)` all reuse one `$inject` field
(`Throwable`) checked at the paused `resume:` label, reusing all
existing `finally`, `with`, `async with`, nested-loop, and `except`
handlers without duplicating cleanup blocks.

Also includes:
- Sync generator classes implement `java.lang.AutoCloseable`, enabling
  `contextlib.closing(gen())` and `close()` on `Iterator[T]` /
  `Generator[T, None, None]` parameters.
- `yield from subgen()` propagates `close()` to `subgen` (even when
  `subgen` is a named generator, matching CPython).
- `except GeneratorExit:` compiles cleanly.

Prerequisite `generator-try-except` (Seq #20) is already implemented.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: generator-try-except
- **Sequence**: 37
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/generators.py
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/loops.py
- Py2APK/compiler_j/exceptions.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/passes/calls.py
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib/contextlib.py
- Py2APK/stdlib_cache.py
- tests/_compile_helpers.py
- tests/idioms/generator_close.py
- tests/test_cli_compile_generator.py
- tests/test_async_generators.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/generator-close/facts.md`](facts.md)
- **Execution Plan**: [`goals/generator-close/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Cleanup After Implementation
- **Workspace artifacts**: delete build and cache output created by this goal (`dist/`, `bin/`, `sila`, `.cache/`, coverage and profile dumps, `*.test`, `.py2apk/jasmin-baseline.json`) before certification; these are gitignored and must not outlive the work.
- **Temp state**: remove goal-specific temp stores, fixtures, worktrees, and home/XDG sandboxes; no wildcard deletes, remove only what this goal created.
- **Verify**: `sila clean --repo --dry-run` reports nothing attributable to this goal, and `git status` stays clean.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/generator-close/goal.md)` or `[goal: generator-close]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/generator-close/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
