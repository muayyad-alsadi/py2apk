# Goal: Close small syntax, global, lambda, slice, and format chores

## Goal Description

Close seven small Python-to-Jasmin gaps (plus four directly related bugs
in the same code paths). They span pre-Pass-1 normalization, Pass 2
rewrites, targeted writer hooks, and runtime helpers, and share one
idiom suite and one closure.

1. **`from asyncio import` and aliased `asyncio` calls**: normalize
   unshadowed `from asyncio import to_thread, create_task, run,
   ensure_future, gather` (including `as` aliases) and `import asyncio
   as aio` to canonical `asyncio.<name>` calls before Pass 1, and allow
   those compiler-only names in `_bind_module_names`.
2. **More mutable module `global` types**: keep the one-item list path
   for `int`, `str`, `float`, and add `bool`, `long`, `double`, `bytes`,
   `object`, and `dict`; extend module static fields and box classes
   (`ctx.box_classes`) for class objects, annotated `T | None` (including
   `= None`), `list[T]`, and `set[T]`.
3. **`lambda` and nested `def` default arguments**: support default
   arguments on `lambda` (including creation-time value capture such as
   `[lambda i=i: i for i in range(3)]`, local multi-arity calls, `key=`,
   `map`, and Java listeners) and on nested `def` used as values.
4. **`dict |= pairs`**: lower `d |= pairs` (list, `zip`, `.items()`,
   or generator RHS, including attribute/subscript targets like
   `c.d |= pairs`) via `_as_dict` guarded by `dict` target type, keeping
   in-place `_dict_augmented_assign` semantics.
5. **Stepped slice assignment, stepped `del`, and slice eval order**:
   implement stepped slice assignment in `_slice_store` + a runtime
   helper beside `list_slice_assign`, add stepped slice deletion
   (`del items[a:b:s]`) in `lower_del_subscript`, and fix `_slice_store`
   evaluation order so RHS evaluates before target and bounds.
6. **Inline `slice(...)` subscript and `sugar.py` shadowing**: rewrite
   unshadowed `xs[slice(stop)]`, `xs[slice(start, stop)]`, and
   `xs[slice(start, stop, step)]` to `ast.Slice` before Pass 1 (covering
   load, store, `del`, unannotated returns, and class fields, with
   literal `None` args mapped to omitted bounds), and add
   `is_builtin_call` shadowing checks to `is_map_multi` and
   `is_filter_none`.
7. **Small `%` format chores, `"%s" % tuple_var` fix, and stale format
   docs**: enable `%.*d` (and `%*.3d` across `d`/`i`/`u`/`o`/`x`/`X`),
   support known-arity tuple variables for all `%` templates (including
   `"%d %d" % pair_var` and fixing silent wrong output on `"%s" % t`),
   add regression idioms for already-shipped `z`, `n`, and negative
   `%0*d`, keep `"%b"` rejected (matching CPython), and clean up stale
   format entries in `docs/not-covered.md`, `docs/covered.md`, and
   `ROADMAP.md`.

Prerequisites `ast-passes`, `closures`, and `text-formats` are already
implemented. Every removed item or out-of-scope bug lands on an explicit
goal (`#51`–`#57`) listed in [facts.md](facts.md).

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: ast-passes, closures, text-formats
- **Sequence**: 49
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/call_forms.py
- Py2APK/compiler_j/collections.py
- Py2APK/compiler_j/expr.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/lambdas.py
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/await_suspend.py
- Py2APK/compiler_j/passes/calls.py
- Py2APK/compiler_j/passes/closures.py
- Py2APK/compiler_j/passes/scope.py
- Py2APK/compiler_j/passes/statements.py
- Py2APK/compiler_j/passes/sugar.py
- Py2APK/compiler_j/passes/text_formats.py
- Py2APK/stdlib/py2apk.py
- tests/idioms/pass2_syntax_chores.py
- tests/test_ast_passes.py
- tests/test_cli_compile_collections.py
- tests/test_cli_compile_fstring.py
- tests/test_cli_compile_lambda.py
- tests/test_function_defaults.py
- tests/test_async_await.py
- docs/ast-passes.md
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/pass2-syntax-chores/facts.md`](facts.md)
- **Execution Plan**: [`goals/pass2-syntax-chores/plan.md`](plan.md)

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
2. Implementation is committed with `(goals/pass2-syntax-chores/goal.md)` or `[goal: pass2-syntax-chores]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/pass2-syntax-chores/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
