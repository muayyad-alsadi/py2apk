# Plan: Support `KeyError(msg)` with a message argument

Read [facts.md](facts.md) first.

## Phase 1 — Reproduce and test

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `KeyError` and exception constructors. Run `ripwire . --grep="KeyError"`
      to inspect all current mappings.
- [ ] Add `raise KeyError("missing")` and `except KeyError as e:` cases
      to `tests/idioms/exceptions.py` (or a dedicated test in
      `tests/test_try_exits.py`). Confirm it fails today.

## Phase 2 — Wire `KeyError(msg)`

- [ ] Enable the 1-argument constructor for `KeyError(msg)` in
      `Py2APK/compiler_j/exceptions.py` / `builtins.py` (and check
      whether any other mapped Python exception has the same gap).
- [ ] Verify `Py2APK/stdlib/requests.py:84` (`raise KeyError(key)`)
      compiles cleanly.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md` if needed. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record a `sila lesson`, run `sila facts verify`, write
      `goals/keyerror-message/evidence.md` with `Verdict: PASS`, and run
      `sila handoff`.
- [ ] Run `sila gate`, commit with `(goals/keyerror-message/goal.md)`
      under `feat:`, certify via `sila goals certify`, and reconcile
      `sila goals`.
