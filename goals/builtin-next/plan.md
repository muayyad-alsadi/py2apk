# Plan: Support `next(it)` and `next(it, default)` builtin

Read [facts.md](facts.md) first.

## Phase 1 — Tests first

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `next`, `StopIteration`, and `Iterator`. Run `ripwire . --for=`
      for builtin call lowering.
- [ ] Add `tests/idioms/builtin_next.py` covering `next(it)` on a
      generator and `iter(list)`, catching `StopIteration` on
      exhaustion, and `next(it, default)` with primitive and object
      defaults. Confirm it fails today.

## Phase 2 — Implement `next()`

- [ ] Add `next(it)` and `next(it, default)` lowering in
      `Py2APK/compiler_j/builtins.py` (using `hasNext()` / `next()` on
      `java.util.Iterator` and mapping exhaustion to `StopIteration`
      when no default is given).
- [ ] Reject invalid arity or keyword arguments with clear source-line
      errors.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record a `sila lesson` or `memo`, run `sila facts verify`, write
      `goals/builtin-next/evidence.md` with `Verdict: PASS`, and run
      `sila handoff`.
- [ ] Run `sila gate`, commit with `(goals/builtin-next/goal.md)` under
      `feat:`, certify via `sila goals certify`, and reconcile
      `sila goals`.
