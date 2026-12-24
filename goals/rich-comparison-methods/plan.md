# Plan: Support `__lt__` and `@dataclass(order=True)` with `<`, `sorted`, `min`, and `max`

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [ ] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [ ] Add `tests/idioms/rich_comparison.py`: each operator, the reflected
      call, `NotImplemented`, inheritance, a dataclass with `order=True`,
      chains, `sorted`, `.sort`, `min`, `max`, objects in tuples, and
      `total_ordering`. Confirm that it fails.
- [ ] Add rejection tests for a class with no order method.

## Phase 2 — Implementation

- [ ] Record the order methods in the index, and add the interface.
- [ ] Call them in `compare.py`, and from `order` and `sort_order`.
- [ ] Write the methods of `@dataclass(order=True)`.

## Phase 3 — Verification and closure

- [ ] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_compare.py tests/test_cli_compile_lambda.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `feat:`, certify, and reconcile `sila goals`.
