# Plan: The scans of the Jasmin writer move to pass 2

Read [facts.md](facts.md) first. Start when `ast-passes` and
`generator-try-except` are done. Commit each phase by itself.

## Phase 1 — The reference

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `mutable_lists`, `local_hints`, and `non_final_locals`. Record each
      query and its match count. Run `ripwire . --impact=` for
      `_non_final_names`, `_classify_lists`, and `_hint_locals`.
- [ ] Save the Jasmin text of each file in `tests/idioms` and of each
      template. Use the compare script of `ast-passes`.

## Phase 2 — `_non_final_names`

- [ ] Add the processor `function_facts` in `passes/facts.py`. Register
      it last on each function in `passes/__init__.py`. It marks the
      names that get a value two times.
- [ ] The writer reads the mark. Remove `non_final_locals`, and its save
      and restore in the generators.
- [ ] Test: the case of `generator-try-except` with a stale
      `non_final_locals` still passes. The compare script shows no
      change.

## Phase 3 — `_classify_lists`

- [ ] Find if `_accepts_list_array` can run without a writer object, with
      the Java method catalog in `ctx`. If it cannot, stop this phase,
      and write the reason in `evidence.md`.
- [ ] `function_facts` writes `$grown[T]` on each list local that grows.
      The writer reads it. Remove `mutable_lists` and `field_list_ids`,
      and their save and restore.
- [ ] The compare script shows no change.

## Phase 4 — `hints.py`

- [ ] Find if `_walk_types` can run without a writer object. If it
      cannot, stop here, and write the reason in `evidence.md`. The goal
      can close without this phase.
- [ ] `function_facts` writes the type as an annotation, such as
      `x: int | None = 0`. Remove `local_hints`.
- [ ] The compare script shows no change.

## Phase 5 — Verification

- [ ] Update `docs/ast-passes.md`: the facts that pass 2 writes.
      Run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/writer-scans/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 6 — Closure

- [ ] Check all completed tasks in `goals/writer-scans/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/writer-scans/goal.md)` under `refactor:`.
- [ ] Certify: `sila goals certify writer-scans --evidence=goals/writer-scans/evidence.md`,
      or `sila goals audit writer-scans`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
