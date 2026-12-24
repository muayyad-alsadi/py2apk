# Facts: Order lists, tuples, and bytes with `<`, `<=`, `>`, `>=`, `sorted`, `min`, and `max`

## Measured

2026-12-25, commit `7931c01`, JVM and CPython:
- `[1] < [2]`, `(1,) < (2,)`, `b"a" < b"b"`, chains, and `min([2, 1], [1, 5])`
  fail with `an order needs two numbers, two str, or two sets`.
- `[] < [1]` and `[] == [1]` fail with `an empty list has no element type`.
  `() < (1,)` fails with `an empty tuple has no element type`.
- Two `object` lists or bytes compile, and then stop with
  `ClassCastException: a number is needed, not [1]`.
- `sorted` and `.sort` of tuples, lists, bytes, `bool`, and `object` fail
  with `sorted() needs int, float, double, long, or str`.
  `sorted(d.items())` fails, with and without `key=`.
- `"\U0001F600" > "\uFFFF"` is `False`. CPython gives `True`.
- `sorted([0.0, -0.0])` gives `[-0.0, 0.0]`. CPython keeps the order.
- A prototype of this scope passed the idioms, and the compare and
  collections tests. It was about 30 lines in the compiler.

## Current state

- `_check_compare_link` in `Py2APK/compiler_j/compare.py` allows numbers,
  `str`, two sets, or `object`. It gets types, not nodes.
- `_ordered_jump` emits the test. Chains use it through
  `_compare_link_jump`. For `object`, it calls `set_lt`, `set_le`, `set_gt`,
  or `set_ge`, and these call `order`.
- `_require_orderable` in `Py2APK/compiler_j/collections.py`, and
  `_require_ordering` and `_compare_kind` in `Py2APK/compiler_j/lambdas.py`,
  limit `sorted`.
- `_extreme_call` in `Py2APK/compiler_j/builtins.py` builds an
  `ast.Compare`, so `min` and `max` need no change.
- A list of one type that does not grow, and a tuple of one type, are the
  same Java array. A list that grows is an `ArrayList`. A mixed tuple is an
  `Object[]`. `bytes` is a `byte[]`, and `as_array` reads its items as
  numbers from -128 to 127.
- `_compare_operand_type` and `_emit_compare_operand` already accept an
  inline `set()`.

## Decisions

- `order` returns -1, 0, 1, or 2. 2 means "no order": NaN, or two sets that
  do not contain each other. With 2, all four operators are `False`.
- `sorted` uses a second function, `sort_order`, with a total order, because
  Java can stop with an error when a `Comparator` is not consistent. NaN is
  last, and `0.0` equals `-0.0`. `Collections.sort` with no comparator
  cannot order arrays.
- Find the first pair of items that is not equal, and order only that pair.
  `(None, 1) < (None, 2)` is `True`, and `(None, 1) < (1, 2)` raises
  `TypeError`. If no pair is different, the shorter one is less.
- Compare bytes as 0 to 255. Test for `byte[]` before all other arrays.
- For two `str`, use `String.compareTo`. Only when the first different
  characters are both `\uD800` or higher, compare the code points.
- Reject at compile time what the code or the type shows: a list literal, or
  a list that grows, with a tuple literal or a mixed tuple; a sequence with a
  number, a `str`, or a set; `bytes` with a list; and `list[int]` with
  `list[str]`.
- Changed during the work: an `ArrayList` beside a tuple is not rejected.
  `tuple(xs)` and `t + (1,)` also make an `ArrayList`, so the rule stopped
  correct code such as `tuple(xs) < (1, 3)`.
- Keep the error text of `sorted(n)` for an `int`.
- The code stays in the compiler, not in a pass (a departure from the SHOULD
  in `AGENTS.md`), because it needs resolved types. Write this in
  `evidence.md`.

## Constraints

- Each operand runs one time. A chain stops at the first false link.
- `sorted` stays stable, also with `reverse=True`.
- Run `touch Py2APK/stdlib` after each edit there, and confirm that the
  stdlib compiled.
- A Java method that is new to `Py2APK/stdlib/py2apk.py` needs a row in
  `Py2APK/stdlib_cache.py`.
- No new dependency.

## Known limits (write them in `docs/not-covered.md`)

- When only the run-time value is known, a list and a tuple of the same type
  give a result, not a `TypeError`. The goal `compiler-gaps` has it.
- `[n] <= [n]` with the same NaN object is `True` in CPython, `False` here.
- `list[int] < list[str]` is rejected, also when one list is empty.

## Git Pin Points
- goal created: `d4331db`
- goal claimed: `2588af5`
- goal first verification passed: `6bbadfd`
- goal last verification passed: `6bbadfd`
