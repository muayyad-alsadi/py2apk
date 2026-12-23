# Plan: Two AST passes, with processors that anyone can add

Read [facts.md](facts.md) first, and the eleven rules in it.

## Phase 1 — Tests and baseline first

- [x] Run `sila prime` and record the time. Run `sila recall` for
      `NodeTransformer`, `rewrite_calls`, and `AST pass`. Record each
      query and its match count. Run `ripwire . --impact=` for
      `rewrite_calls`, `infer_types`, `compile_py2j`, `_hold_value`, and
      each function in the table "Rewrites moving out of the Jasmin
      writer".
- [x] Add a `just` recipe (e.g. `just jasmin-snapshot` / `just jasmin-diff`)
      that compiles all `tests/idioms` and templates (using helpers from
      `tests/test_templates_compile.py`), normalizes temporary names,
      and diffs against a saved baseline with an explicit allowlist for
      known diffs (`assert`, etc.). Record the baseline before any code
      change, and measure Pass 2 (`rewrite_calls`) baseline time on
      `kitchensink` (median of 10 runs).
- [x] Add `tests/idioms/ast_sugar.py` with the five new forms (including
      mixed-type `print(0, *items, 9)`, `print(*a, *b)`, chained `in`
      and `not in` with side-effect middle operand, `map` with 2, 3, and
      4 lists + a `lambda`, `filter(None, items)`, `from math import pi,
      e, tau` + `as` alias + local shadowing, `dict(gen)`, and
      `xs.extend(gen)`). It fails now.
- [x] Add `tests/test_ast_passes.py` with:
      - a source-in / source-out table (`ast.dump` or normalized
        `ast.unparse`, since `$` names cannot be re-parsed);
      - negative rows that must not change: `1 < x < 3`, `map(f, a)`,
        `filter(f, items)`, `del name`, `for a, b in rows`,
        `for i, x in enumerate(rows)`, `async def` with `yield from`,
        and an unsupported `match` pattern;
      - an AST validator checking that every node has `lineno` and valid
        `Load`/`Store` contexts, with no shared AST node references.

## Phase 2 — The two passes

- [x] Add `Py2APK/compiler_j/passes/__init__.py` with:
      - `register_processor(name, is_applicable, process)` rejecting
        duplicate names;
      - `processor_off(name)` context manager (and `disabled: Collection[str] = ()`
        parameter on `lower`) so tests never leak global state;
      - `Ctx` with `new_name(prefix)` (reset per `lower` call),
        `in_async_function: bool` (maintained on the traversal stack),
        and `error(node, msg)` (includes processor name, source path,
        and user line);
      - `lower(tree, *, source=None, disabled=())` running `infer_types`,
        then one children-first walk. On each node, run applicable
        processors in registration order. A `list[stmt]` result is valid
        only in a statement list and ends the loop for that node. New
        descendants are not revisited. Stamp locations on new subtrees
        only (no whole-tree `ast.fix_missing_locations`).
- [x] Call `lower` in `compile_py2j`.
- [x] Move each rewrite of `_PythonCalls` to processors in
      `passes/calls.py`, keeping the exact relative order (e.g.
      `_replace_builtin_key` before container rewrites) and using
      `ctx.in_async_function` for `yield from`. Add the two one-line
      expansions (`dict(gen)` in `_made_container` and `xs.extend(gen)`
      in `_reads_all_items`). Remove `rewrite_calls` when it has no
      caller. Verify the Phase 1 Jasmin check shows no change.
- [x] Test the rules on day one:
      - idempotence: a second pass 2 changes nothing (`ast.dump` equal)
        on every file in `tests/idioms`, every template, and every table
        row;
      - errors include the processor name and user line;
      - duplicate processor registration raises an error;
      - `processor_off(name)` restores the old behavior and cleans up;
      - order meta-test verifies registration order in
        `passes/__init__.py`.

## Phase 3 — Move six rewrites out of the writer

All in `passes/statements.py`. Move and register one rewrite at a time
in `passes/__init__.py`. After each move, run the Phase 1 Jasmin diff
and affected tests (`ripwire . --affected=<file>`), then remove the
replaced code from the writer. Consider committing after Phase 3 under
`refactor:`.

- [x] `match` (`lower_match_statement`, `_pattern_test`). Return `list[stmt]`
      to hold a non-`Name` subject. Copy repeated nodes cleanly.
- [x] `del d[k]` (`_delete_statement`). Handle multi-target `del x, d[k]`
      by returning `list[stmt]` splitting `del x` and `d.pop(k)`. Keep
      `del name` in the writer. Verify `_classify_lists` still marks
      `del xs[i]` as grown.
- [x] `assert`: lower `assert x` to `if not x: raise AssertionError()`
      and `assert x, m` to `if not x: raise AssertionError(str(m))`.
      Test no-message, string, int, bool, `None`, and list messages on
      JVM vs CPython. Allowlist and record the Jasmin change in
      `evidence.md`, then re-baseline.
- [x] `a[i] += v` and `a.b.c += v` (`_augmented_assign`). Return
      `list[stmt]` to hold non-`Name` receiver/index. Use `ast.Load()`
      on `BinOp.left` and `copy.deepcopy` where reused. Skip `ast.Slice`.
      Keep `Name` handling in `module.py` (used by `sum()` at
      `builtins.py:280`). Allowlist any temp-count Jasmin diff in
      `evidence.md`.
- [x] `print(*items)` (`_spread_print`). Emit the final `sep.join(...)`
      form directly.
- [x] `divmod(a, b)` (`_divmod_call`). Lower to
      `(($h1 := a) // ($h2 := b), $h1 % $h2)` (omitting `:=` for plain
      `Name`/`Constant` args). Test inside `while` tests, `and`/`or`,
      `IfExp`, comprehensions, and lambdas to prove exact evaluation
      count and order.

## Phase 4 — Five new forms

Processors in `passes/sugar.py` (registered in `passes/__init__.py`),
plus one companion binding in `module.py`.

- [x] `a < b in c` (any comparison chain containing `in` or `not in`,
      including `not in` and chains of length 3+): lower to `and`-joined
      comparisons. For any non-`Name`/non-`Constant` intermediate value,
      bind `($h := expr)` inline in the left comparison so it runs once
      and preserves short-circuiting. Leave chains without `in`/`not in`
      unchanged.
- [x] `print(a, *items, ...)`: generalize the unified `print` processor
      to handle any mix of plain and starred args (`print(0, *items)`,
      `print(*a, *b)`, `print(a, *items, b)`), emitting
      `print(sep.join([str(a)] + [str($x) for $x in items]), end=...)`
      directly in final form (no unlowered starred list). Keep `sep=`
      and `end=`, and reject unsupported keywords. Move
      `print(1, *[2, 3])` out of `_REJECTED` in
      `tests/test_pythonic_types.py`.
- [x] `map(f, a, b, ...)`: lower any `N >= 2` sequences to
      `[f($x1, $x2, ...) for $x1, $x2, ... in zip(a, b, ...)]`. When `f`
      is an `ast.Lambda`, inline its body using its parameter names.
      Test 2, 3, and 4 sequences, empty and unequal lengths, side effects,
      and lambdas.
- [x] `filter(None, items)`: lower to `[$x for $x in items if $x]`.
- [x] `from math import pi, e, tau` (and `as` aliases): bind math
      constants in `_bind_math_from_import` (`module.py:1079`) rather
      than walking the module in pass 2, so mixed imports (`from math
      import pi, sqrt`), function-scope imports, and local/parameter
      shadowing all work without breaking rules 3 and 4. Keep errors for
      unknown names and `inf`/`nan`.

## Phase 5 — Verification

- [x] Write `docs/ast-passes.md`: the two passes, the eleven rules, and
      how to add a processor. Link it from `docs/README.md`, and update
      `README.md` if architecture wording changes. Add one rule to
      `AGENTS.md`: a new form of Python that can be written as a form
      that compiles SHOULD be a processor, not new code in the Jasmin
      writer.
- [x] Measure Pass 2 compile time on `kitchensink` (median of 10 runs,
      target < 50 ms) and write the numbers in `evidence.md`.
- [x] Update `docs/covered.md` (noting eager list semantics for `map`)
      and `docs/not-covered.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [x] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [x] Record a `sila case` for the processor mechanism. Run
      `sila facts verify`, and record the exit code and the violation
      delta. Write `goals/ast-passes/evidence.md` with `Verdict: PASS` on
      its own line and a `sila/memory-writes/v1` block.
- [x] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 6 — Closure

- [x] Check all completed tasks in `goals/ast-passes/plan.md`.
- [x] Run `sila gate` before committing.
- [x] Commit with `(goals/ast-passes/goal.md)` (`refactor:` for Phases
      2–3, `feat:` for Phase 4, or one attributed commit if squashed).
- [x] Certify: `sila goals certify ast-passes --evidence=goals/ast-passes/evidence.md`,
      or `sila goals audit ast-passes`.
- [x] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
