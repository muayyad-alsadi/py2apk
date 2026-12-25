# Plan: Close the small gaps between the compiler and CPython in one pass

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [x] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [x] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [x] Add `tests/idioms/compiler_gaps.py` with one function for each part,
      and each row of facts. Confirm that each row fails now.
- [x] Add rejection tests: `min(1, 2, default=3)`, `len(5)`,
      `frozenset([1]).add(2)`, `<` on a class with no order method, and a
      literal above 64 bits. `-9223372036854775808` is valid.
- [x] Add tests to `tests/test_cli_compile_command.py`: an import that is
      not supported, and `def f(x: long = 1.5)`, give one line and exit
      code 1, with no traceback.
- [x] Add tests to `tests/test_cli_compile_stdlib.py`: `from_json` and
      `json.dumps` of a dataclass with `double`, `long`, `double | None`, and
      `long | None` fields, with and without a default, and with six `double`
      fields. Run them on the JVM with the `org.json` shim of that file.
- [x] Measure the two loops of facts (integers and tuples) one time, and
      record both choices with `sila memo`.

## Phase 2 — Implementation

Do the parts in this order. Run only the idiom of this goal after each part,
and run the test files one time at the end.

- [x] Part 7: `double` and `long` fields in `from_json` and `json.dumps`.
- [x] Part 5: one place for errors, module-level calls, and the type of a
      captured variable from its constructor call.
- [x] Part 1: `pow`, `len(range(...))`, `default=`, and `2 ** n` in a
      `float` place.
- [x] Part 2: the processors, `frozenset`, `None` items, inline empty
      containers, and the text of views.
- [x] Part 3: order methods, `order=True`, and `functools.total_ordering`,
      with `sorted`, `min`, `max`, and objects in a tuple.
- [x] Part 4: the literal error, exact arithmetic, and `long` for a
      constant mask.
- [x] Part 6: tuples with the chosen option. Then enable the set operators and
      `isdisjoint` on `d.items()`, and make `<` of a list and a tuple a
      `TypeError`, also for `object` values.
- [x] Part 8: `+` and `*` in `_operate_container`, after part 6, because the
      result for two tuples must be a tuple.
- [x] Remove each repaired limit from `docs/not-covered.md`.

## Phase 3 — Verification and closure

- [x] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [x] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_arithmetic.py tests/test_cli_compile_collections.py tests/test_cli_compile_command.py tests/test_cli_compile_compare.py tests/test_cli_compile_lambda.py tests/test_cli_compile_stdlib.py tests/test_number_widening.py`,
      and `ripwire . --quality-delta --format=lines`.
- [x] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `feat:`, certify, and reconcile `sila goals`.
