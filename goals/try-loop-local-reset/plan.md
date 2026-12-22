# Plan: Stop `_run_body` from resetting `try`-born locals in loops

Read [facts.md](facts.md) first.

## Phase 1 — Reproduce and baseline

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `_run_body`, `_define_born`, and `try` locals in loops. Run
      `ripwire . --impact=_run_body` and `--impact=_define_born`.
- [ ] Run `just jasmin-snapshot` before editing.
- [ ] Add `tests/idioms/try_loop_locals.py` covering a `while`/`for`
      loop with a local first assigned inside `try` on iteration 0 and
      read on later iterations (for `int`, `float`, and object locals),
      plus a handler reading the local when the first iteration raises.
      Confirm it fails against CPython today.

## Phase 2 — Fix initialization placement

- [ ] Move `_define_born` default initialization out of the loop body
      (for example to method prologue or before the outermost enclosing
      loop) so each slot is initialized once for the JVM verifier
      without clobbering loop-carried values.
- [ ] Verify `-Xverify:all` passes on all `try`/`except`/`finally` and
      loop combinations in `tests/test_try_exits.py` and
      `tests/idioms/try_loop_locals.py`.

## Phase 3 — Verification and closure

- [ ] Inspect `just jasmin-diff` and document the expected prologue
      change in `evidence.md`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record a `sila lesson`, run `sila facts verify`, write
      `goals/try-loop-local-reset/evidence.md` with `Verdict: PASS`, and
      run `sila handoff`.
- [ ] Run `sila gate`, commit with `(goals/try-loop-local-reset/goal.md)`
      under `fix:`, certify via `sila goals certify`, and reconcile
      `sila goals`.
