# Goal: Repair `try`/`except` in a generator

## Goal Description

A generator with `try`/`except` does not work today. The compiler stops
with a `KeyError`, or the program stops at start with a `VerifyError`:

```python
def numbers(lines: list[str]) -> Iterator[int]:
    for line in lines:
        try:
            yield int(line)
        except ValueError:
            print("skip", line)
```

This is normal Python, with no `asyncio`. After this goal, it prints the
same text on the JVM and on CPython. The same repair applies to async
generators.

In addition to fixing the `KeyError` and `VerifyError`, this goal closes
closely related low-risk generator exception and state bugs:

- Slot-based generator spill fields (`name`, then `name$slot`), loaded
  once at method entry before `lookupswitch` (outside every `.catch`
  range) and saved for every generator slot at each `yield` (including
  active/shadowed handler names and `$`-prefixed names from
  `ast-passes`, excluding `$yield`). This fixes popped handler
  `KeyError`s, handler descriptor collisions, `VerifyError`s on resume,
  and silent wrong output when a local is first assigned after a `yield`
  in a loop or shadowed by `except ... as e` in a loop.
- Exhausting a generator (`$state = -1`) when an uncaught exception
  escapes `next()` or `anext()`, so `hasNext()` returns `False` and
  subsequent iteration stops, matching CPython.
- Saving, resetting, and restoring generator-body and `@contextmanager`
  compiler state (`non_final_locals`, `regions`, `loops`, `handlers`,
  `mutable_lists`, `field_list_ids`, and `local_hints`) so a prior
  method cannot leak stale lambda-capture or list state.
- Explicitly rejecting `yield` inside `finally` with
  `yield in finally is not supported` in ordinary generators, async
  generators, and `@contextmanager` functions (checked before
  `_split_context_body`). A `yield` in the `try` body of a context
  manager stays valid and its `finally` runs in `__exit__`.
- Covering `contextlib.suppress(...)`, `with`, and `yield from` inside
  `try` in sync generators, and verifying every generated class with
  `-Xverify:all` (plus an optional D8 check when a cached R8/D8 JAR is
  present).

This goal is small, and it needs no other goal. It is **not** a part of
`async-suspend`. That goal is challenging, and it needs this goal first.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 20
- **Shape**: ship
- **Tier**: immediate
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/exceptions.py
- Py2APK/compiler_j/generators.py
- Py2APK/compiler_j/module.py
- tests/idioms/generator_try.py
- tests/test_cli_compile_generator.py
- tests/test_async_generators.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/generator-try-except/facts.md`](facts.md)
- **Execution Plan**: [`goals/generator-try-except/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/generator-try-except/goal.md)` or `[goal: generator-try-except]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/generator-try-except/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
