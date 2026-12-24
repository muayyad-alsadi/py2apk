# Plan: Support `dict.popitem()`, `set.pop()`, and `dict.keys()` set operations

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock, run `sila prime` and `sila recall` for `popitem`
      and `dict.keys`, and run `ripwire . --impact=_container_binop --format=lines --limit=20`.
- [ ] Run `just jasmin-snapshot` before editing.
- [ ] Add `tests/idioms/collection_pop_views.py` covering `dict.popitem()`
      (LIFO + empty `KeyError`), `set.pop()` (non-empty + empty `KeyError`),
      and `d.keys()` with `|`, `&`, `-`, `^`, and `isdisjoint`, plus unit
      tests in `tests/test_cli_compile_collections.py`.

## Phase 2 — Implement methods and view operators

- [ ] Add `dict.popitem()` and `set.pop()` helpers in
      `Py2APK/stdlib/py2apk.py` (then `touch Py2APK/stdlib`) and wire them
      plus `dict.keys()` set ops and `isdisjoint` in
      `Py2APK/compiler_j/containers.py`.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff`, delete `.py2apk/jasmin-baseline.json`, update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_collections.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record `sila memo`, run
      `sila facts verify`, write `evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`) and standalone `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `feat:`, certify, and
      reconcile `sila goals`.
