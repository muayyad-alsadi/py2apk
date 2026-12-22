# Plan: Property setter, set operators, and slice assignment

Read [facts.md](facts.md) first. Start when `ast-passes` is done.

## Phase 1 — Tests first, and the question of types

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `property setter`, `set operators`, and `slice`. Record each query
      and its match count. Run `ripwire . --impact=_local_types`.
- [ ] Add `tests/idioms/typed_rewrites.py`: a setter with `=` and `+=`,
      each set operator and its `=` form, and a slice assignment that
      makes the list shorter and longer. It fails now.
- [ ] Answer the open question of facts. Write the answer in facts, and
      choose: processor or Jasmin writer.

## Phase 2 — The rewrites

- [ ] The setter: rename the setter method of the class to a name that
      the user cannot have. `t.v = x` calls it.
- [ ] Set operators: add helpers to `Py2APK/stdlib/py2apk.py`, then run
      `touch Py2APK/stdlib`. `a | b` calls the helper. `a |= b` changes
      `a`.
- [ ] Slice assignment: a helper in `py2apk.py`. On an array that must
      change its length, give a clear error.
- [ ] Each case that cannot work gives one clear error at the user's line.

## Phase 3 — Three rewrites of the writer

Required. Follow the choice of Phase 1.

- [ ] Run `ripwire . --impact=` for `_zip_call`, `_each_value`, and
      `_times_minus_one`. Save the Jasmin of `tests/idioms` and the
      templates. Use the compare script of `ast-passes`.
- [ ] If Phase 1 chose processors: move `zip`, then `sum` and the others
      over a generator, then `-x`, one at a time, to `passes/typed.py`.
      A loop that stops early (`any`, `all`) uses `ctx.before` and
      `break`. If `async-suspend` has not yet added `ctx.before(stmt)`
      to `Py2APK/compiler_j/passes/__init__.py`, add it here with an
      unconditional-position guard (`ctx.can_hold` is `False` inside
      `BoolOp` RHS, `IfExp`, `While.test`, comprehensions, and lambdas),
      and keep lazy-position `any`/`all` safe. After each move, the
      compare script shows no change, and the old code leaves the writer.
- [ ] If Phase 1 chose the writer: they stay. Write the reason for each
      one in `evidence.md`.

## Phase 4 — Verification

- [ ] Update `docs/covered.md` and `docs/not-covered.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/typed-rewrites/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 5 — Closure

- [ ] Check all completed tasks in `goals/typed-rewrites/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/typed-rewrites/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify typed-rewrites --evidence=goals/typed-rewrites/evidence.md`,
      or `sila goals audit typed-rewrites`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
