# Goal: Preserve aliasing when passing lists to mutating `list[T]` parameters

## Goal Description
Fix silent wrong output when a `list[T]` parameter is mutated (`xs[0] = v`,
`+=`, `*=`, `append`, `extend`, `insert`, `pop`, `remove`, `clear`, `sort`,
`reverse`, `del`, slice store), aliased, stored in a field, returned, captured,
yielded, compared with `is`, or forwarded to a mutating callee. Uses
whole-program Pass-1 `$grown[T]` (`ArrayList`) parameter promotion (never
copy-back), keeping `[T` for read-only parameters, `main(args: list[str])`,
and Java/Android overrides.

## Dependencies & Execution Order
- **Mode**: Independent (do not run in parallel with `chained-list-assign`;
  run #41 first)
- **Depends On**: none
- **Sequence**: 42
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/facts.py
- Py2APK/compiler_j/passes/closures.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/hints.py
- Py2APK/compiler_j/places.py
- Py2APK/compiler_j/generators.py
- Py2APK/compiler_j/lambdas.py
- Py2APK/compiler_j/async_await.py
- Py2APK/cli_compile.py
- Py2APK/stdlib/bisect.py
- tests/idioms/list_param_alias.py
- tests/test_list_param_alias.py
- tests/test_cli_compile_command.py
- docs/covered.md
- docs/not-covered.md
- docs/ast-passes.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/list-param-alias/facts.md`](facts.md)
- **Execution Plan**: [`goals/list-param-alias/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/list-param-alias/goal.md)` or `[goal: list-param-alias]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/list-param-alias/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
