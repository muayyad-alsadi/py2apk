# Plan: Functions in functions, nonlocal, global, and generator values

Read [facts.md](facts.md) first. Start when `ast-passes` is done.

## Phase 1 — Tests first, and the open questions

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `closure`, `nonlocal`, `captured local`, and `generator expression`.
      Record each query and its match count. Run
      `ripwire . --impact=_local_types`.
- [ ] Add `tests/idioms/closures.py` with each form of the goal table. It
      prints the same text on CPython; on the JVM it fails now.
- [ ] Answer the three open questions of facts with small programs. Write
      each answer in facts.

## Phase 2 — The processors

All in `passes/closures.py`. Register them in `passes/__init__.py`.

- [ ] Add `ctx.add_top_level(stmt)` and `ctx.function` to the context of
      `ast-passes`. A statement of `add_top_level` goes at the end of the
      module after the walk. It must be in its final form, because no
      pass runs on it. If `writer-scans` has already landed, also attach
      function facts to any top-level function added via `add_top_level`.
- [ ] A function in a function: move it to the top level with
      `ctx.add_top_level`. The locals it reads become its first
      parameters, with types from `_local_types`. A name that changes
      after the `def` goes in a box. Each call becomes a call of the new
      function. A use as a value becomes a lambda.
- [ ] `nonlocal`, and a lambda that captures a name that changes: the
      name goes in a box, in the outer function and in the inner one.
- [ ] `global`: the name goes in the box of the module.
- [ ] A generator value and `enumerate` as a value: a new top-level
      generator function. The first `for` list is an argument.
- [ ] Each case that cannot work gives one clear error at the user's line,
      with a hint. Add these rows to `tests/test_ast_passes.py`.

## Phase 3 — Verification

- [ ] Update `docs/covered.md` and `docs/not-covered.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/closures/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 4 — Closure

- [ ] Check all completed tasks in `goals/closures/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/closures/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify closures --evidence=goals/closures/evidence.md`,
      or `sila goals audit closures`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
