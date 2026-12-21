# Plan: `str.format`, `format()`, and more `%` forms, as f-strings

Read [facts.md](facts.md) first. Start when `ast-passes` is done.

## Phase 1 — Tests first

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `format spec`, `percent formatting`, and `str.format`. Record each
      query and its match count.
- [ ] Add `tests/idioms/text_formats.py`: each form of the goal table,
      with `int`, `float`, and `str` values, positional and named fields,
      `{}` with no number, `{{` and `}}`, an argument used two times, and
      `%-*s`. It fails now.

## Phase 2 — The processors

All in `passes/text_formats.py`. Register them in `passes/__init__.py`.

- [ ] `str.format` on a literal: an f-string. Save an argument with `:=`
      when the rules of facts need it.
- [ ] `format(x, spec)`: `f"{x:spec}"`. A spec that is not a literal
      becomes a nested field, if the f-string code accepts it. If not,
      keep the error.
- [ ] `%(name)s` on a literal: the `%` form with a tuple of
      `m["name"]` values.
- [ ] `%*d`, `%*s`, `%-*s`, and `%.*f`: an f-string with a nested width or
      precision, and the alignment of `%`.
- [ ] Each case that cannot work keeps one clear error at the user's line.
      Add these rows to `tests/test_ast_passes.py`.

## Phase 3 — Verification

- [ ] Update `docs/covered.md` and `docs/not-covered.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/text-formats/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 4 — Closure

- [ ] Check all completed tasks in `goals/text-formats/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/text-formats/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify text-formats --evidence=goals/text-formats/evidence.md`,
      or `sila goals audit text-formats`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
