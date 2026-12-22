# Plan: Support generator `close()` and consumer early-break cleanup

Read [facts.md](facts.md) first. Start when `generator-try-except` is
done.

## Phase 1 — Tests first

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `generator close` and `GeneratorExit`. Run `ripwire . --impact=`
      for `_generator_class` and `_for_values`.
- [ ] Add `tests/idioms/generator_close.py` covering explicit
      `gen.close()` (normal, already exhausted, repeated call) and
      consumer `break` out of `for x in gen():` with active `finally`
      and `with` blocks. Confirm it fails today.

## Phase 2 — Implement `close()` and loop cleanup

- [ ] Add `close()` to generated sync generator classes in
      `Py2APK/compiler_j/generators.py` that dispatches on `$state` to
      run active `finally` / `__exit__` cleanup (innermost to outermost)
      and sets `$state = -1`.
- [ ] Wire `for` loop early exit (`break` / `return` / exception) over a
      generator in `Py2APK/compiler_j/loops.py` to invoke `close()`.
- [ ] Add compile and `-Xverify:all` tests in
      `tests/test_cli_compile_generator.py`.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md` (removing the
      abandoned-generator cleanup caveat). Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record a `sila case` or `lesson`, run `sila facts verify`, write
      `goals/generator-close/evidence.md` with `Verdict: PASS`, and run
      `sila handoff`.
- [ ] Run `sila gate`, commit with `(goals/generator-close/goal.md)`
      under `feat:`, certify via `sila goals certify`, and reconcile
      `sila goals`.
