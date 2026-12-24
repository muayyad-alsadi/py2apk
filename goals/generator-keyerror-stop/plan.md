# Plan: Separate KeyError from StopIteration in generator loops

Read [facts.md](facts.md) first.

## Phase 1 — Reproduce and baseline

- [ ] Run `sila prime`, `sila recall` for `KeyError` and `StopIteration`, and
      `ripwire . --for="NoSuchElementException generator" --legend=compact`.
- [ ] Add `tests/idioms/generator_keyerror.py` covering a generator that
      triggers `KeyError` (both `d[k]` and explicit `raise KeyError()`) inside
      a `for` loop and inside `try`/`except KeyError`. Confirm it ends
      silently today.

## Phase 2 — Separate exception types

- [ ] Distinguish `KeyError` from `StopIteration` in
      `Py2APK/compiler_j/exceptions.py`, `Py2APK/compiler_j/generators.py`,
      `Py2APK/compiler_j/loops.py`, and `Py2APK/stdlib/py2apk.py` (then
      `touch Py2APK/stdlib`).
- [ ] Confirm `tests/idioms/generator_keyerror.py` matches CPython and
      existing generator and dict tests pass.

## Phase 3 — Verification and closure

- [ ] Update `docs/covered.md`; run `ripwire . --doc-drift --legend=compact`
      until `drift="0"`.
- [ ] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Record a `sila lesson`, run `sila facts verify`, write `evidence.md`
      with `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under `fix:`,
      certify via `sila goals certify`, and reconcile `sila goals`.
