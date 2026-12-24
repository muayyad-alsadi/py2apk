# Goal: Support non-finite floats, Python float text, and math predicates

## Goal Description
Emit valid Jasmin bytecode for IEEE 754 infinity and NaN constants in both
32-bit `float` (`F`) and 64-bit `double` (`D`) slots (`math.inf`, `math.nan`,
`from math import inf, nan`, `import math as m`, `1e400`/`1e999`, dataclass
defaults, and `double` module constants). Route scalar float/double text
(`print()`, `str()`, `repr()`, f-strings, `%s`/`%r`) and `float()`/`double()`
string parsing through CPython-compatible helpers, add `math.isinf`,
`math.isnan`, and `math.isfinite` (safe for Android minSdk 21), and fix
`int()` and `%`/`//` on non-finite floats.

## Dependencies & Execution Order
- **Mode**: Independent (coordinates with `print-eval-order` — do not run in
  parallel; both edit `calls.py` and `test_print_call_and_bytes_text.py`)
- **Depends On**: none
- **Sequence**: 32
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/expr.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/passes/calls.py
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib_cache.py
- tests/_compile_helpers.py
- tests/idioms/math_special_floats.py
- tests/test_ast_passes.py
- tests/test_print_call_and_bytes_text.py
- tests/test_cli_compile_fstring.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/math-special-floats/facts.md`](facts.md)
- **Execution Plan**: [`goals/math-special-floats/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/math-special-floats/goal.md)` or `[goal: math-special-floats]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/math-special-floats/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
