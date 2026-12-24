# Plan: Order lists, tuples, and bytes with `<`, `<=`, `>`, `>=`, `sorted`, `min`, and `max`

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [x] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [x] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [x] Run `ripwire . --impact=SYM --format=lines --limit=20` for
      `_check_compare_link`, `_ordered_jump`, `order`, `_require_orderable`,
      and `_require_ordering`.
- [x] Add `tests/idioms/sequence_ordering.py`. Confirm that it fails:
      - the four operators on list, tuple, and bytes: equal, prefix,
        different item, empty, nested, a `None` before the difference, and
        `b"\x80" > b"\x7f"`;
      - inline `[]`, `()`, `list()`, and `tuple()`, with `<` and with `==`;
      - `[1] < [1.0]`, `[1] < [1.5]`, `[True] < [2]`, `(1, "a") < (2, 3)`,
        `(1, "a") < (1, "b")`; a list that grows with a literal; slices;
      - NaN in a list, `0.0` and `-0.0`, values above `2**53`, sets in
        tuples;
      - `object` on both sides, and `TypeError` for bytes with a list;
      - chains with a log of side effects; `if`, `while`, `not`, `and`, and
        a conditional expression;
      - `sorted`, `.sort`, `min`, and `max` on tuples, lists, bytes, `bool`,
        and `list[object]`; a `key=` that gives a tuple; `reverse=True` with
        equal keys; `sorted(d.items())` with and without `key=`; 100 tuples
        with NaN keys;
      - emoji and `"\uFFFF"` with `<`, and in `sorted`.
- [x] Add rejection tests: `[1] < (1,)` as literals, `[1] < 2`, `[1] < "a"`,
      `{1} < [1]`, `b"a" < [97]`, `[1] < ["a"]`. In
      `tests/test_cli_compile_lambda.py`, two rows expect an error for a
      `bool` sort. Move them to the accepted cases.

## Phase 2 — Implementation

- [x] `Py2APK/stdlib/py2apk.py`: give `order` the cases for sequences, bytes,
      sets, and code points. Add `sort_order`. Make `set_lt`, `set_le`,
      `set_gt`, and `set_ge` one test of `order`, and keep their names. Read
      the items by index, and do not copy each sequence.
- [x] `compare.py`: accept two sequences in `_check_compare_link`, and call
      the same helpers in `_ordered_jump`. Accept an inline empty list or
      tuple, as for `set()`. Check literals where the nodes are known. The
      new text is `an order needs two numbers, two str, two sets, or two
      sequences`.
- [x] `collections.py` and `lambdas.py`: accept sequence, `bool`, and
      `object` items and keys, with `sort_order` in the comparator. Read
      `d.items()` in `sorted` as `(key, value)` tuples. Use `sort_order` for
      `float` and `double` too, so `-0.0` keeps its place.

## Phase 3 — Verification and closure

- [x] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [x] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_compare.py tests/test_cli_compile_collections.py tests/test_cli_compile_lambda.py`,
      and `ripwire . --quality-delta --format=lines`.
- [x] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `feat:`, certify, and reconcile `sila goals`.
