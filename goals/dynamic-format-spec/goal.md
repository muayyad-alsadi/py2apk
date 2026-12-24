# Goal: Support dynamic and composed format specs and fix format helper bugs

## Goal Description
Support runtime and composed format specs (`format(x, spec_var)`,
`f"{x:{spec_var}}"`, `f"{x:{align}{w}.{p}f}"`, `"{:{spec}}".format(...)`,
`format_map`, mutable-global specs) across `int`, `long`, `float`, `double`,
`bool`, `str`, `None`, and `object` (with `!s`/`!r`/`!a` conversions, `z`,
and `n`), and fix existing formatting helper bugs (`f"{n:0d}"` crash,
`0=15_.1f` grouping, `05c`/`=5c`, `int | None` width VerifyError, `None`
NPE, strict `object` spec checks, and `"%.*f"` precision).

## Dependencies & Execution Order
- **Mode**: Independent (do not run in parallel with `math-special-floats`,
  `builtin-next`, `keyerror-message`, or `set-comparisons`; run after
  `math-special-floats` if possible)
- **Depends On**: none
- **Sequence**: 43
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/text_formats.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/expr.py
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib_cache.py
- tests/idioms/dynamic_format_spec.py
- tests/test_ast_passes.py
- tests/test_cli_compile_fstring.py
- docs/covered.md
- docs/not-covered.md
- docs/ast-passes.md
- README.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/dynamic-format-spec/facts.md`](facts.md)
- **Execution Plan**: [`goals/dynamic-format-spec/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/dynamic-format-spec/goal.md)` or `[goal: dynamic-format-spec]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/dynamic-format-spec/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
