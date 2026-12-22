# Plan: `*args`, `**kwargs`, keyword-only parameters, and other defaults

Read [facts.md](facts.md) first. Start when `ast-passes` is done.

## Phase 1 — Tests first, and the open questions

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `varargs`, `kwargs`, and `default parameter`. Record each query and
      its match count. Run `ripwire . --impact=_index_source` and
      `--impact=_module_constant_literal`.
- [ ] Add `tests/idioms/call_forms.py` with each form of the goal table,
      also from a second module. It fails now.
- [ ] Answer the two open questions of facts. Write each answer in facts.

## Phase 2 — The processors

All in `passes/call_forms.py`. Register them in `passes/__init__.py`.

- [ ] Make `_read_tree` call `lower` of `ast-passes`, so the index sees
      the new signatures. Add `ctx.project`, the index of the other
      modules. The Jasmin of the test programs does not change.
- [ ] The signature: `*args`, `**kwargs`, keyword-only, and
      positional-only become plain parameters. The index keeps the place
      of `*args` and `**kwargs`.
- [ ] The calls: pack the extra arguments in a list, and the extra
      keywords in a dict. Use the index for a function of another module.
      `f(*items)` and `f(**options)` pass the value as it is.
- [ ] A default that is not a literal: a module value, and the call sites
      pass it. A tuple of literals is also a module value.
- [ ] Each case that cannot work gives one clear error at the user's line.
      Add these rows to `tests/test_ast_passes.py`.
- [ ] Find one module of the standard library that fails now only because
      of `*args`. Show that it compiles. Write its name in `evidence.md`.

## Phase 3 — Verification

- [ ] Update `docs/covered.md` and `docs/not-covered.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/call-forms/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 4 — Closure

- [ ] Check all completed tasks in `goals/call-forms/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/call-forms/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify call-forms --evidence=goals/call-forms/evidence.md`,
      or `sila goals audit call-forms`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
