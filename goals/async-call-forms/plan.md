# Plan: Compile more async forms: module-level run, captured locks, and kept tasks that fail

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [ ] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [ ] Add `tests/idioms/async_call_forms.py`: a module-level
      `asyncio.run`, a nested `async def` that uses an outer `Semaphore`,
      `Lock`, and a class of the project. Confirm that each form fails now.
- [ ] Add a test in `tests/test_async_await.py`: a kept task that fails
      prints its traceback after `System.gc()`, and an awaited one prints
      nothing. Give the test a time limit, and look again until it ends.

## Phase 2 — Implementation

- [ ] Compile `asyncio.run` at module level, with the deadlock test of
      facts.
- [ ] Infer the type of a captured variable from a constructor call.
- [ ] Report the error of a kept task that nobody awaited.

## Phase 3 — Verification and closure

- [ ] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_async_await.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `feat:`, certify, and reconcile `sila goals`.
