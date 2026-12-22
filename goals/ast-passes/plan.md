# Plan: Two AST passes, with processors that anyone can add

Read [facts.md](facts.md) first, and the ten rules in it.

## Phase 1 — Tests first

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `NodeTransformer`, `rewrite_calls`, and `AST pass`. Record each
      query and its match count. Run `ripwire . --impact=` for
      `rewrite_calls`, `infer_types`, `compile_py2j`, `_hold_value`, and
      each function in the table "Rewrites inside the Jasmin writer".
- [ ] Before any change, save the Jasmin text of each file in
      `tests/idioms` and of each template in a scratch folder. Write a
      small script that makes the names of temporaries equal, then
      compares. This is the check for "no change".
- [ ] Add `tests/idioms/ast_sugar.py` with the five new forms. It fails
      now.
- [ ] Add `tests/test_ast_passes.py`. One table: source in, source out
      (`ast.unparse`). Add rows that must not change: `1 < x < 3`,
      `map(f, a)`, `filter(f, items)`, `del name`, and a `match` with a
      pattern that the writer refuses now.

## Phase 2 — The two passes

- [ ] Add `Py2APK/compiler_j/passes/__init__.py` with
      `register_processor(name, is_applicable, process)`, a `Ctx` with
      `new_name` and `before` (rules 8 and 9), and `lower(tree)`. `lower`
      runs `infer_types`, then one walk. The walk visits the children
      first. Then it runs each processor whose check is true, in order. A
      list result ends the loop for that node. It ends with
      `ast.fix_missing_locations`.
- [ ] Call `lower` in `compile_py2j`.
- [ ] Move each rewrite of `_PythonCalls` to a processor in
      `passes/calls.py`. Remove `rewrite_calls` when it has no caller. The
      check of Phase 1 shows no change.
- [ ] Test the rules: a second pass 2 changes nothing on each program of
      `tests/idioms`. An error in a new form names the user's line. A
      processor that is turned off in a test gives the old result again.

## Phase 3 — Move seven rewrites out of the writer

All in `passes/statements.py`. Move one rewrite at a time. After each
one, run the check of Phase 1, then remove the old code from the writer.

- [ ] `match` (`_match_statement`, `_pattern_test`). A subject that is not
      a name goes to `ctx.before`.
- [ ] `assert` becomes `if not x: raise AssertionError(m)`. The program
      output stays the same. Write the Jasmin change in `evidence.md`.
- [ ] `print(*items)` (`_spread_print`).
- [ ] `for a, b in rows` (`_for_unpacked`).
- [ ] `a[i] += v` and `a.b.c += v` (`_augmented_assign`). `a` and `i` go
      to `ctx.before` when they are not names.
- [ ] `del d[k]` (`_delete_statement`). `del name` stays in the writer.
- [ ] `divmod(a, b)` (`_divmod_call`). `a` and `b` go to `ctx.before`
      when they are not names.

## Phase 4 — Five new forms

All in `passes/sugar.py`.

- [ ] `a < b in c` becomes `a < b and b in c`. If `b` is not a name or a
      constant, use `:=`, so `b` runs one time. Change only a chain that
      has `in` or `not in`.
- [ ] `print(a, *items)` becomes `print(*[a, *items])`. Keep `sep=` and
      `end=`. Register it before the `print(*items)` processor.
- [ ] `map(f, a, b)` becomes `[f(x, y) for x, y in zip(a, b)]`, with
      names from `ctx.new_name`. Use the same form for three lists.
- [ ] `filter(None, items)` becomes `[x for x in items if x]`.
- [ ] `from math import pi` becomes `import math`, and each use of `pi`
      becomes `math.pi`. Do this for each name `X` where `math.X`
      compiles now. Other names keep their error.

## Phase 5 — Verification

- [ ] Write `docs/ast-passes.md`: the two passes, the ten rules, and how
      to add a processor. Link it from `docs/README.md`. Add one rule to
      `AGENTS.md`: a new form of Python that can be written as a form
      that compiles SHOULD be a processor, not new code in the Jasmin
      writer.
- [ ] Measure the compile time of `kitchensink` before and after, three
      times each. Write the numbers in `evidence.md`.
- [ ] Update `docs/covered.md` and `docs/not-covered.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record a `sila case` for the processor mechanism. Run
      `sila facts verify`, and record the exit code and the violation
      delta. Write `goals/ast-passes/evidence.md` with `Verdict: PASS` on
      its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 6 — Closure

- [ ] Check all completed tasks in `goals/ast-passes/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/ast-passes/goal.md)` under `refactor:`.
- [ ] Certify: `sila goals certify ast-passes --evidence=goals/ast-passes/evidence.md`,
      or `sila goals audit ast-passes`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
