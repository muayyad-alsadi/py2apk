# Plan: Functions in functions, nonlocal, global, and generator values

Read [facts.md](facts.md) first. Prerequisites (`ast-passes`,
`typed-rewrites`, and `writer-scans`) are complete. Commit each delivery
phase separately (generator values, then inner functions/boxes/`nonlocal`,
then `global`) so each step stays reversible.

## Phase 1 — Baseline, `_local_types`, and tests

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `closure`, `nonlocal`, `captured local`, and `generator expression`.
      Record each query and its match count. Run `ripwire . --impact=`
      for `_local_types`, `infer_types`, `run_pass2`, and
      `collect_function_facts`.
- [ ] Run `just jasmin-snapshot` before any code edit so later phases
      verify zero unintended diffs with `just jasmin-diff`.
- [ ] Extend `_local_types` (`Py2APK/compiler_j/infer.py:281`) for `for`
      targets, `with` targets, tuple unpacking, `p[0]`, comprehensions,
      `max(p)`, `sorted(p)`, `d.get()`, and `self` (from enclosing
      `ClassDef`). Verify zero unintended diffs with `just jasmin-diff`.
- [ ] Add three separate idiom files (so one failure does not hide the
      others):
      - `tests/idioms/closures_genexpr.py`: `g = (x * 2 for x in items)`,
        `for y in (genexpr)`, `return (genexpr)`, genexpr as project-fn
        arg, two `for` clauses + `if` filter + eager/lazy side-effect
        log, two independent instances, `e = enumerate(items, start=k)`
        as a value, plus unchanged regressions (`for i, x in enumerate`,
        `zip`, `map`, `reversed`, `range`, `dict`/`sorted`/`join`/`sum`
        over genexpr).
      - `tests/idioms/closures_nested.py`: inner `def` called directly
        and as a value (with and without captures), returned closure
        factory, late binding after `def`, `nonlocal` (`int`, `str | None`,
        `list[int]` + `append`), two closures sharing one box, 3-level
        nested `nonlocal`, self-recursive and sibling-calling inner
        `def`, nested `def` inside a class method capturing `self`,
        nested generator `def`, inner `async def`, reassigned local /
        parameter / loop-var lambda captures, and `for`/`with`/`except`/
        `AugAssign` writes to boxed names.
      - `tests/idioms/closures_global.py`: module global incremented by
        two functions, a reader function with no `global` statement
        placed *before* the writer function, and `int`/`str`/`float`
        globals.

## Phase 2 — `Ctx` extensions and generator values (commit 1)

All processors in `Py2APK/compiler_j/passes/closures.py`, registered in
`Py2APK/compiler_j/passes/__init__.py` *before* `function_facts`.

- [ ] Extend `Ctx` in `passes/__init__.py` with `add_top_level(stmt)`,
      enclosing function/class tracking, and parent context so value
      processors do not hijack fused consumers. Append `add_top_level`
      statements at module end after the walk, and unconditionally run
      `collect_function_facts` (`passes/facts.py`) on every added
      top-level function.
- [ ] Lower value-position `GeneratorExp` (including `for y in (...)`,
      `return (...)`, and project-fn args) and `enumerate(items, start)`
      to top-level `$` generator functions (`-> Iterator[T]`, adding
      `from collections.abc import Iterator` if missing), without
      hijacking `dict`, `sorted`, `join`, `list`, `extend`, `sum`,
      `any`, `all`, `min`, `max`, `For.iter`, or `comprehension.iter`.
- [ ] Verify `closures_genexpr.py`, pass-2 idempotence (`run_pass2`
      twice, comparing `ast.dump` and `FunctionFacts`), and
      `just jasmin-diff`.

## Phase 3 — Inner functions, single-field box classes, and `nonlocal` (commit 2)

- [ ] Rewrite nested `def`, `nonlocal`, and mutable captures at the
      outermost enclosing function (before `function_facts`). Generate
      one single-field box class per needed type (never a 1-item list),
      box variables assigned after `def` or captured lists that mutate
      (`append`), allocate loop boxes before the loop, rewrite
      `AugAssign` directly (`$box.v = $box.v + 1`), and route
      non-attribute targets (`for`, tuple, `with`, `except`, `del`)
      through a `$held` temporary.
- [ ] Propagate captures to a fixed point for self-recursive and
      sibling-calling inner functions; infer/propagate return types for
      hoisted unannotated inner functions; rename `self` when hoisting
      from a method; use plain function name when no captures and
      `Callable` + `lambda` when capturing; use `$` names via
      `ctx.new_name` so same-named nested defs never collide.
- [ ] Update obsolete refusal tests that now compile
      (`tests/test_python_idioms.py:631`,
      `tests/test_cli_compile_lambda.py:463`,
      `tests/test_writer_scans.py:28`) and add explicit error + hint
      rows in `tests/test_ast_passes.py` for: decorated inner `def`,
      local class, inner `def` with defaults used as value, `lambda
      i=i:`, unclear captured type, and unclear genexpr element type.
- [ ] Verify `closures_nested.py`, idempotence, AST validator (Rule 11),
      and `just jasmin-diff`.

## Phase 4 — `global` (commit 3)

- [ ] Collect `global` names in Pass 1 (`infer_types`) into `Ctx` so
      Pass 2 stays one walk and rewrites every read and write in the
      module (including earlier functions without a `global` statement).
- [ ] Lower supported module globals (`int`, `str`, `float`) to a 1-item
      module list; emit clear errors with hints for unsupported module
      global types (objects, annotated `[None]`) and cross-module
      mutable globals.
- [ ] Verify `closures_global.py` and `just jasmin-diff`.

## Phase 5 — Verification

- [ ] Update `docs/ast-passes.md` (`add_top_level`, `Ctx` additions, and
      Pass 1 global collection), `docs/covered.md`, `docs/not-covered.md`
      (also documenting the `ArrayList`-to-array parameter copy bug under
      "Results that differ from CPython"), and `ROADMAP.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record a `sila case` for the single-field box class and hoisting
      mechanism (and a `lesson` for the 1-item list copy trap). Run
      `sila facts verify`, and record the exit code and violation delta.
      Write `goals/closures/evidence.md` with `Verdict: PASS` on its own
      line and a `sila/memory-writes/v1` block.
- [ ] Remove `.py2apk/jasmin-baseline.json` and any temp files. Verify
      `sila clean --repo --dry-run` reports nothing from this goal. Run
      `sila handoff "<summary>" --open="..."` and record the ID.

## Phase 6 — Closure

- [ ] Check all completed tasks in `goals/closures/plan.md`.
- [ ] Run `sila gate` before the final commit.
- [ ] Commit with `(goals/closures/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify closures --evidence=goals/closures/evidence.md`,
      or `sila goals audit closures`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
