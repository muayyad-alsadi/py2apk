# Goal: Deepen compiler and stdlib hotspots and extract list promotion

## Goal Description
Split peak complexity functions in `calls.py`, `module.py`, and
`stdlib/py2apk.py` (including `_fmt_float_core`, shared number formatting
helpers, and `parse_float`), extract shared AST helpers into `ast_util.py`
and fixed-point list promotion from `infer.py` into `list_promotion.py`, and
reduce all targeted functions below ccx 15 with zero Jasmin diffs.

## Dependencies & Execution Order
- **Mode**: Dependent (depends on `refactor-zero-cycles` #27, which stabilizes
  `jasmin-diff` and shares `passes/closures.py`, `module.py`, `indexer.py`,
  and `~/.cache/py2apk/stdlib_j`)
- **Depends On**: refactor-zero-cycles
- **Sequence**: 28
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/ast_util.py
- Py2APK/compiler_j/list_promotion.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/generators.py
- Py2APK/cli_compile.py
- Py2APK/stdlib/py2apk.py
- tests/test_list_param_alias.py
- tests/test_cli_compile_fstring.py
- tests/test_cli_compile_stdlib.py
- tests/test_print_call_and_bytes_text.py
- docs/diagram.md
- docs/diagram.html

## References
- **Shared Understanding & Fact Sheet**: [`goals/refactor-compiler-hotspots/facts.md`](facts.md)
- **Execution Plan**: [`goals/refactor-compiler-hotspots/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/refactor-compiler-hotspots/goal.md)` or `[goal: refactor-compiler-hotspots]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/refactor-compiler-hotspots/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
