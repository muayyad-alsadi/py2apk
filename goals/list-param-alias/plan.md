# Plan: Preserve aliasing when passing an `ArrayList` to a `list` parameter

Read [facts.md](facts.md) first.

## Phase 1 — Reproduce and design

- [ ] Run `sila prime` and `sila recall` for `ArrayList`, `list parameter`,
      and `toArray`. Run `ripwire . --impact=` for list argument
      conversion in `calls.py` and `collections.py`.
- [ ] Add `tests/idioms/list_param_alias.py` covering an `ArrayList`
      passed to a function that mutates `xs[0] = 9` (and `xs[0] += 1`)
      and verifying the caller sees the updated value. Confirm it fails
      against CPython today.
- [ ] Decide the minimal ABI strategy (e.g. passing `ArrayList` directly
      for internal Python functions that mutate/grow a `list[T]`
      parameter, or copying back / using `ArrayList` when annotated as
      mutable, while preserving `[T` for Java/Android interop). Write
      the decision in `facts.md`.

## Phase 2 — Implement and verify

- [ ] Implement the chosen parameter-passing fix in `collections.py`,
      `calls.py`, and `module.py`.
- [ ] Run `just check`, `just lint`, full tests, and
      `ripwire . --quality-delta --legend=compact`.
- [ ] Update `docs/not-covered.md` (removing the list-copy caveat) and
      run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Record a `sila lesson`, run `sila facts verify`, write
      `goals/list-param-alias/evidence.md` with `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `fix:`, certify, and
      reconcile `sila goals`.
