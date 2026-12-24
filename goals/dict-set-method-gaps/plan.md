# Plan: Add the missing forms of dict and set methods, `frozenset`, `None` items, and the text of views

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [ ] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [ ] Test `d.setdefault(k)` first, and add its error to facts.
- [ ] Add `tests/idioms/dict_set_method_gaps.py` with each form of the goal,
      each with an empty container, one item, and an `object` item. Confirm
      that it fails.
- [ ] Add rejection tests for `frozenset([1]).add(2)` and `dict.fromkeys()`.

## Phase 2 — Implementation

- [ ] Add the processors for `update`, `fromkeys`, and set methods with many
      arguments.
- [ ] Add `frozenset`.
- [ ] Allow `None` as a key and an item, and methods on an inline empty
      container.
- [ ] Print views as CPython does, in `print`, `str`, `repr`, and f-strings.

## Phase 3 — Verification and closure

- [ ] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_collections.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `feat:`, certify, and reconcile `sila goals`.
