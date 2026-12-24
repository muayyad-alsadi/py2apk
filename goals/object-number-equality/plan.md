# Plan: Compare boxed numbers by exact value, and stop the wraparound of literal `**` and `<<`

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [x] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [x] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [x] Run `ripwire . --impact=SYM --format=lines --limit=20` for `same`,
      `order`, `operate`, `list_index`, `_equality_call`, and
      `_numeric_kind`.
- [x] Run the test files of this goal, and record each test that already
      fails.
- [x] Add `tests/idioms/object_number_equality.py`. Confirm that it fails:
      - each row of the table in facts;
      - pairs of `int`, `float`, `bool`, `long`, and `double`; the edges
        `2**53` and `2**63`; NaN, infinity, and `-0.0`; all ten NaN orders;
      - nested list, tuple, set, dict, bytes, and dataclass; `T | None` with
        a number and with `None`;
      - chains of `==`, `!=`, and `<`, with a log of side effects;
      - `in`, `index`, `remove`, `count`, `[]`, `get`, `pop`, `setdefault`,
        `discard`, `add`, `update`, and `|` with `1` and `1.0`;
      - `2**31`, `2**40`, `2**62`, `(-2) ** 40`, `1 << 40`; a `long`
        parameter, return, and local; untyped `**`;
      - `c: int = 2 ** 3` and `xs[2 ** 2]` still work.
- [x] Add rejection tests for `2 ** 63` and `2 ** 100`.

## Phase 2 — Implementation

- [x] `Py2APK/stdlib/py2apk.py`: add the exact number comparison and
      `_find_key`. Use them in `same`, `_same_entries`, `order`, `set_le`,
      `set_lt`, `set_ge`, `set_gt`, `contains`, `list_index`, and the dict
      and set helpers. Add a `Set` branch to `same`.
- [x] `operate`: use `int_pow` for `int ** int` when the exponent is 0 or
      more. Raise `0.0 cannot be raised to a negative power`, with the same
      class that `/` by zero raises, for 0 to a negative power.
- [x] `compare.py`: send `object`, set, `T | None`, and `object` item pairs,
      and typed lists of different number types, to `same`. Box both sides in
      `_compare_link_jump`. Allow `int | None == float`. Compare typed
      `long` with `double`, and `int` with `float`, exactly.
- [x] `comprehensions.py` and `containers.py`: use `_find_key` for `in`,
      lookups, and inserts, only in the cases of "Decisions".
- [x] `expr.py`, `types.py`, and `base.py`: widen literal `**` and `<<`, and
      int arithmetic in a `long` place. Give a clear error above 64 bits.
- [x] In `docs/covered.md`, correct the text that says two objects use
      `Object.equals`. In `docs/not-covered.md`, correct the line about
      `2 ** 40`.

## Phase 3 — Verification and closure

- [x] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [x] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_compare.py tests/test_cli_compile_arithmetic.py tests/test_cli_compile_collections.py tests/test_number_widening.py`,
      and `ripwire . --quality-delta --format=lines`.
- [x] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `fix:`, certify, and reconcile `sila goals`.
