# Goal: Support module-constant format templates and specs

## Goal Description

Allow `str.format()`, `str.format_map()`, `%` formatting (both plain
`%d`/`%f` and extended `%(k)s`/`%*d`), `format(x, SPEC)`, and
`f"{x:{SPEC}}"` when the template or format spec is an immutable
module-level string constant (not shadowed or `global`), by replacing
the name with a fresh `ast.Constant` in Pass 2 before `format_builtin`.

Prerequisite `text-formats` (Seq #29) is already implemented.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: text-formats
- **Sequence**: 44
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/text_formats.py
- tests/idioms/const_format_templates.py
- tests/test_ast_passes.py
- tests/test_cli_compile_fstring.py
- docs/ast-passes.md
- docs/covered.md
- docs/not-covered.md
- README.md
- ROADMAP.md
- goals/dynamic-format-spec/facts.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/const-format-templates/facts.md`](facts.md)
- **Execution Plan**: [`goals/const-format-templates/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/const-format-templates/goal.md)` or `[goal: const-format-templates]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/const-format-templates/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
