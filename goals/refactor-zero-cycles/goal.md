# Goal: Eliminate dependency cycles in compiler passes and test helpers

## Goal Description
Stabilize nondeterministic Jasmin output on HEAD, break the 8-file
`TYPE_CHECKING` cycle in `Py2APK/compiler_j/passes/` via `passes/registry.py`,
break the hidden runtime cycle through `passes/call_forms.py` by moving it to
`Py2APK/compiler_j/call_forms.py`, eliminate the 2-file test cycle (and 5
duplicated JVM tool lookups) via `tests/_compile_helpers.py`, and add a
stdlib-only cycle regression test (`tests/test_import_cycles.py`) to enforce
0 cycles (top-level, lazy, and `TYPE_CHECKING`).

## Dependencies & Execution Order
- **Mode**: Independent (must run before `refactor-compiler-hotspots` #28,
  which depends on this goal)
- **Depends On**: none
- **Sequence**: 27
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/registry.py
- Py2APK/compiler_j/passes/call_forms.py
- Py2APK/compiler_j/call_forms.py
- Py2APK/compiler_j/passes/await_suspend.py
- Py2APK/compiler_j/passes/calls.py
- Py2APK/compiler_j/passes/closures.py
- Py2APK/compiler_j/passes/facts.py
- Py2APK/compiler_j/passes/statements.py
- Py2APK/compiler_j/passes/sugar.py
- Py2APK/compiler_j/passes/text_formats.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/async_await.py
- Py2APK/compiler_j/generators.py
- Py2APK/compiler_j/containers.py
- tests/_compile_helpers.py
- tests/test_import_cycles.py
- tests/test_ast_passes.py
- tests/test_function_defaults.py
- tests/test_print_call_and_bytes_text.py
- tests/test_async_await.py
- tests/test_async_runtime.py
- tests/test_byte_slice.py
- tests/test_cli_compile_arithmetic.py
- tests/test_cli_compile_fstring.py
- tests/test_cli_compile_generator.py
- tests/test_cli_compile_stdlib.py
- tests/test_gzip_decompress.py
- tests/test_python_idioms.py
- tests/test_pythonic_types.py
- tests/test_super_init.py
- tests/test_urlopen.py
- docs/ast-passes.md
- docs/diagram.md
- docs/diagram.html

## References
- **Shared Understanding & Fact Sheet**: [`goals/refactor-zero-cycles/facts.md`](facts.md)
- **Execution Plan**: [`goals/refactor-zero-cycles/plan.md`](plan.md)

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
2. `ripwire . --report` reports 0 cycles, `tests/test_import_cycles.py` reports 0 cycles (including lazy and `TYPE_CHECKING` imports), and `PYTHONHASHSEED=0 just jasmin-diff` shows 0 diffs after Phase 0.
3. Implementation is committed with `(goals/refactor-zero-cycles/goal.md)` or `[goal: refactor-zero-cycles]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
4. Goal is certified (`goals/refactor-zero-cycles/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
5. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
