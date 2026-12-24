# Goal: Close the small gaps between the compiler and CPython in one pass

## Goal Description
One goal for all gaps that the reviews of 2026-12-25 found, and that do not fit
in another goal. They touch the same files, so they share one idiom file, one
test run, and one closure. Do not split this goal.

1. **Calls**: `pow()`, `len(range(...))`, `default=` in `min` and `max`.
2. **Dicts and sets**: more forms of `update`, `union`, `setdefault`, and
   `fromkeys`; `frozenset`; `None` items; the text of views.
3. **Order methods**: `__lt__` and `@dataclass(order=True)`.
4. **Large integers**: no silent wrong answer.
5. **Module level and errors**: `P = D.pop("a")`, `X = asyncio.run(f())`, a
   captured `Semaphore`, and errors that show a Python traceback.
6. **Tuples**: a tuple is a plain Java array now, so it has no hash by value,
   prints as a list, and equals a list.
7. **Dataclass fields**: a `double` field breaks the class, and a `long` field
   has no JSON.
8. **Untyped sequences**: `+` and `*` on an `object` that holds a list, a
   tuple, or `bytes`.

The three goals above come first, because parts 1, 3, 4, and 6 use their
number rules, order, and set helpers.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: object-number-equality, sequence-ordering, collection-pop-and-views
- **Sequence**: 48
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/base.py
- Py2APK/compiler_j/builtins.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/compare.py
- Py2APK/compiler_j/containers.py
- Py2APK/compiler_j/expr.py
- Py2APK/compiler_j/generic.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/lambdas.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/passes/calls.py
- Py2APK/compiler_j/passes/closures.py
- Py2APK/cli_compile.py
- Py2APK/stdlib/py2apk.py
- Py2APK/stdlib_cache.py
- tests/idioms/compiler_gaps.py
- tests/test_cli_compile_arithmetic.py
- tests/test_cli_compile_collections.py
- tests/test_cli_compile_command.py
- tests/test_cli_compile_compare.py
- tests/test_cli_compile_lambda.py
- tests/test_cli_compile_stdlib.py
- tests/test_number_widening.py
- docs/covered.md
- docs/not-covered.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/compiler-gaps/facts.md`](facts.md)
- **Execution Plan**: [`goals/compiler-gaps/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/compiler-gaps/goal.md)` or `[goal: compiler-gaps]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/compiler-gaps/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
