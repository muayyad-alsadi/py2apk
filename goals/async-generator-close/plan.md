# Plan: Support async generator `aclose()`, `async for` break cleanup, and `contextlib.aclosing`

Read [facts.md](facts.md) first.

## Phase 1 — Tests first

- [ ] Run `sila prime`, `sila recall` for `aclose` and `generator-close`, and
      `ripwire . --for="async generator finally" --legend=compact`.
- [ ] Add `tests/idioms/async_generator_close.py` covering `await agen.aclose()`,
      `async for` early break on temporary vs named async generators, active
      `finally` and `async with` cleanup, and `contextlib.aclosing`.

## Phase 2 — Implement async generator close

- [ ] Emit `aclose()` on async generator classes using the injection-slot
      design from `generator-close` in `Py2APK/compiler_j/async_await.py` and
      `Py2APK/compiler_j/generators.py`.
- [ ] Close temporary async generators on early exit from `async for` in
      `Py2APK/compiler_j/loops.py` and add `aclosing` in
      `Py2APK/stdlib/contextlib.py` (then `touch Py2APK/stdlib`).

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md` and `docs/not-covered.md`; run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila case` or `memo`, run `sila facts verify`, write
      `evidence.md` with `## Memory Writes` (`sila/memory-writes/v1`) and
      standalone `Verdict: PASS`, run `sila handoff`, `sila gate`, commit
      under `feat:`, certify via `sila goals certify`, and reconcile
      `sila goals`.
