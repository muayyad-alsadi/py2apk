# Goal: Match CPython print() evaluation order and keywords

## Goal Description
Make `print()` match CPython: evaluate all positional/starred arguments and
keyword values (`sep`, `end`, `flush`, `file=None`) once, in exact source
order, holding raw values before emitting any output, then convert each value
to text only when written. Covers plain and starred `print()`, `sep=None` /
`end=None` (literal and `str | None`), `flush=`, `file=None`, and shadowing by
a user function named `print`.

## Dependencies & Execution Order
- **Mode**: Independent (coordinates with `math-special-floats` — do not run
  in parallel; both edit `calls.py` and `test_print_call_and_bytes_text.py`)
- **Depends On**: none
- **Sequence**: 33
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/passes/statements.py
- Py2APK/stdlib_cache.py
- tests/idioms/print_eval_order.py
- tests/test_print_call_and_bytes_text.py
- tests/test_ast_passes.py
- docs/covered.md
- docs/not-covered.md
- docs/ast-passes.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/print-eval-order/facts.md`](facts.md)
- **Execution Plan**: [`goals/print-eval-order/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/print-eval-order/goal.md)` or `[goal: print-eval-order]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/print-eval-order/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
