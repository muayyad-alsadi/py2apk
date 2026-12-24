# Plan: Make `just test` select the related tests, and repair 3 tests that fail on `main`

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [ ] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [ ] Run all test files one time, in parallel by file, to find each test
      that fails on `main` now. Write the list in `evidence.md`. This is the
      one full run of this goal, and its reason is that the selector did not
      work.
- [ ] Write a failing test in `tests/test_just_test_selector.py`: with a
      changed `Py2APK/compiler_j/compare.py`, the recipe selects
      `tests/test_cli_compile_compare.py`. With a ripwire that fails, the
      recipe exits with an error.

## Phase 2 — Implementation

- [ ] Give `--affected` the list of changed files. Check the exit code. Add a
      changed `tests/idioms/*.py` file: it selects
      `tests/test_pythonic_types.py`.
- [ ] Repair the 3 tests, and each other failure of Phase 1.
- [ ] Run `just test` with one changed file of the compiler, one of the
      stdlib, and one of the templates. Write the selected tests in
      `evidence.md`.

## Phase 3 — Verification and closure

- [ ] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_arithmetic.py tests/test_number_widening.py tests/test_just_test_selector.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `fix:`, certify, and reconcile `sila goals`.
