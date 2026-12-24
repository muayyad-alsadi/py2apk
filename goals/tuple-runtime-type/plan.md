# Plan: Give tuples their own runtime type: hash by value, text, and difference from a list

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [ ] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [ ] Write each tuple form that `docs/covered.md` names in
      `tests/idioms/tuple_runtime_type.py`, with the table of facts, nested
      tuples, `(1, 2)` and `(1.0, 2)` as one key, a tuple in an f-string,
      `repr`, `e.args`, and `d.items()` with `|`, `&`, `-`, `^`, and
      `isdisjoint`.
- [ ] Build options A and B for `tuple[int, int]` by hand. Measure the loop of
      facts on the JVM, and on Android if a device starts. Choose one, and
      record the reason with `sila memo`.

## Phase 2 — Implementation

- [ ] Add the runtime type, with `equals`, `hashCode`, and `toString`.
- [ ] Change the compiler to the chosen option.
- [ ] Make `==` of a list and a tuple `False`, and `<` a `TypeError`, for
      typed and `object` values.
- [ ] Enable the set operators and `isdisjoint` on `d.items()`, and remove
      the error text of `collection-pop-and-views`.
- [ ] Remove the limits that are repaired from `docs/not-covered.md`.

## Phase 3 — Verification and closure

- [ ] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_collections.py tests/test_cli_compile_compare.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `feat:`, certify, and reconcile `sila goals`.
