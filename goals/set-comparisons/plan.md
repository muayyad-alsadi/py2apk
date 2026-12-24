# Plan: Support set comparison operators `<=`, `<`, `>=`, `>`

Read [facts.md](facts.md) first. Do not run in parallel with
`math-special-floats`, `builtin-next`, or `keyerror-message`.

## Phase 1 — Baseline and tests first

- [x] Claim the goal lock (`sila goals claim set-comparisons`), run
      `sila prime` and record the time. Run `sila recall` for
      `set comparison`. Run `ripwire . --impact=` with
      `--format=lines --limit=20` on `_check_compare_link`, `_ordered_jump`,
      `_chained_compare_jump`, `_compare_link_jump`, `_comparison_operands`,
      and `order`.
- [x] Run `just jasmin-snapshot` **before** adding the failing idiom file.
- [x] Add `tests/idioms/set_comparisons.py` covering:
      - `<=`, `<`, `>=`, `>` on equal, proper subset/superset, overlapping
        incomparable (`{1, 2}` vs `{2, 3}`), disjoint, empty sets, and
        `a <= a` / `a < a`
      - `if`, `while`, `not`, `and`/`or`, stored bool, `return`, lambda,
        comprehension filter, ternary, and non-mutation checks
      - chains (`a < b <= c`, `a < b == c`, `a == b <= c`, `a < b in sets`)
        with side-effect counters proving single evaluation and short-circuit
      - inline `set()` on each side, `== set()`, `!= set()`, `d.keys()` and
        `d.items()` views, `object` on one or both sides, and `{"a"} <= {1}`.
      Confirm it fails today.
- [x] Add table-driven compile-error and Jasmin tests in
      `tests/test_cli_compile_compare.py` rejecting `{1} <= [1, 2]`,
      `[1, 2] <= {1}`, `{1} < 2`, `a < b < [1]`, `d.values() < s`, and
      `set[int] <= set[float]`, and confirming `int`/`str` comparisons emit
      unchanged code.

## Phase 2 — Implement set comparisons

- [x] Add zero-copy `Set` subset/superset helper(s) (size check +
      `containsAll`) and a boolean `object` comparison helper (handling
      `Set` vs `Set` and delegating other pairs to `order`) in
      `Py2APK/stdlib/py2apk.py`; run `touch Py2APK/stdlib`.
- [x] Update `Py2APK/compiler_j/compare.py`:
      - add a set-type helper covering `_HASH_SET` and `Ljava/util/Set;`
      - update `_check_compare_link` (`Py2APK/compiler_j/compare.py:174`)
        for two sets and inline `set()`, rejecting mismatched numeric element
        types and updating the error message
      - update `_comparison_operands` (`Py2APK/compiler_j/compare.py:561`),
        `_chained_compare_jump` (`Py2APK/compiler_j/compare.py:479`), and
        `_compare_link_jump` (`Py2APK/compiler_j/compare.py:504`) for set
        and inline `set()` operands
      - update `_ordered_jump` (`Py2APK/compiler_j/compare.py:279`) to call
        the set helper (swapping stack values for `>=`/`>`) + `ifeq {label}`
        and `return` early, and route `_OBJECT` through the boolean helper.

## Phase 3 — Verification and closure

- [x] Run `just jasmin-diff` (only `object` ordered comparisons may change)
      and delete `.py2apk/jasmin-baseline.json`.
- [x] Update `docs/covered.md` (set bullet and comparison section) and
      `docs/not-covered.md` (non-goals from `facts.md`); run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [x] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_compare.py`,
      and `ripwire . --quality-delta --format=lines`. Do not run
      `just full-test`.
- [x] Run cleanup (`sila clean --repo --dry-run` clean, no leftover temp
      files).
- [x] Record a `sila memo` or `case`, run `sila facts verify`, write
      `goals/set-comparisons/evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`), Pass-2 departure note, and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under `feat:`
      with `(goals/set-comparisons/goal.md)`, certify via
      `sila goals certify`, reconcile `sila goals`, and verify
      `sila goals --json` reports `implemented`, `verified`, and
      `unverified_count: 0`.
