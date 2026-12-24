# Goal: Support `next()`, `iter()`, and PEP 479 generator exhaustion

## Goal Description
Implement Python's sync `next(iterator[, default])`, `iter(iterable)`, and
`iter(callable, sentinel)` builtins across sync generators, generator
expressions, `Iterator[T]`, `itertools`, `re.finditer`, and built-in
containers (`list`, `set`, `dict`, `str`, `tuple`, `range`, `Iterable`, and
`__iter__`). Fixes `_note_iterator` element-type collisions across multiple
`Iterator[T]` types, PEP 479 (`StopIteration` leaking from a generator body
becomes `RuntimeError`), `None` defaults (including `anext(g, None)`), Pass 1
inference, and lambda builtin recognition.

## Dependencies & Execution Order
- **Mode**: Independent (coordinates with `keyerror-message`, `print-eval-order`,
  and `math-special-floats` — do not run in parallel if editing `builtins.py`
  or `calls.py`)
- **Depends On**: none
- **Sequence**: 35
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/builtins.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/generators.py
- Py2APK/compiler_j/loops.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/lambdas.py
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/passes/calls.py
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/stdlib/py2apk.py
- tests/idioms/builtin_next.py
- tests/test_builtin_next.py
- tests/test_cli_compile_generator.py
- tests/test_async_generators.py
- tests/test_ast_passes.py
- docs/covered.md
- docs/not-covered.md
- docs/ast-passes.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/builtin-next/facts.md`](facts.md)
- **Execution Plan**: [`goals/builtin-next/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/builtin-next/goal.md)` or `[goal: builtin-next]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/builtin-next/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
