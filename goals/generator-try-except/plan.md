# Plan: Repair `try`/`except` in a generator

Read [facts.md](facts.md) first. It has the failing programs and the
causes.

## Phase 1 — Tests that fail

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `VerifyError`, `generator`, and `except`. Record each query and its
      match count. Run `ripwire . --impact=_emit_handler` and
      `--impact=_spill_generator_fields`.
- [ ] Add `tests/idioms/generator_try.py`. It prints the same text on the
      JVM and on CPython. It has each program of the table in facts, in a
      plain block, a `for`, and a `while`. Also add two `except` blocks with
      the same name, a nested `try`, `raise` with no value after a `yield`
      in `except`, `else`, and a `with` around a `try`.
- [ ] Add the async generator cases to `tests/test_async_generators.py`.

## Phase 2 — The repair

- [ ] A `yield` saves and loads only the names in use at that place. In an
      `except` block, the caught error is one of them, so `raise` still
      works after the pause.
- [ ] After a pause, the locals are loaded before the protected range
      starts again. The code after the load is still in the `try`.
- [ ] A `yield` in `finally` works, or the compiler gives a clear error:
      `yield in finally is not supported`. Choose the small way, and write
      the choice in `evidence.md`.

## Phase 3 — Verification

- [ ] Run D8 on the output of `tests/idioms/generator_try.py`. It must
      accept each class.
- [ ] Update `docs/covered.md` and `docs/not-covered.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record a `sila lesson` for the two faults. Run `sila facts verify`,
      and record the exit code and the violation delta. Write
      `goals/generator-try-except/evidence.md` with `Verdict: PASS` on its
      own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 4 — Closure

- [ ] Check all completed tasks in `goals/generator-try-except/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/generator-try-except/goal.md)` under `fix:`.
- [ ] Certify: `sila goals certify generator-try-except --evidence=goals/generator-try-except/evidence.md`,
      or `sila goals audit generator-try-except`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
