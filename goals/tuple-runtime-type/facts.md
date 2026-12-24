# Facts: Give tuples their own runtime type: hash by value, text, and difference from a list

## Measured

2026-12-25, commit `7931c01`, JVM and CPython:

| Program | JVM | CPython |
|---|---|---|
| `(1, 2) in {(1, 2): "x"}` | `False` | `True` |
| `len({(1, 2), (1, 2)})` | `2` | `1` |
| `{("x", 1)} == {("x", 1)}` | `False` | `True` |
| `d.items() == {("x", 1), ("y", 2)}` | `False` | `True` |
| `[1] == (1,)`, `x == t` with typed names | `True` | `False` |
| `print(("b", 2), (1,))` | `['b', 2] [1]` | `('b', 2) (1,)` |

## Current state

- `_tuple_type` in `Py2APK/compiler_j/generic.py` gives a tuple of one type
  the array of that type (`tuple[int, int]` is an `int[]`). A mixed tuple is
  an `Object[]`.
- A list that does not grow is also an array of its type.
- `docs/not-covered.md` says that a tuple prints with `[` and `]`.

## Options for Phase 1

- **A. A class `py2apk.Tuple`** with the items, `equals`, `hashCode`, and
  `toString`. It repairs all four points. It costs one more object for each
  tuple, and boxes the numbers.
- **B. Keep the arrays, and wrap a tuple only where it becomes an `object`,
  a key, or an item.** Typed code stays fast. Each place that wraps must also
  unwrap.

`hashCode` must agree with `same` of `object-number-equality`: `(1, 2)` and
`(1.0, 2)` are equal, so they need one hash.

## Constraints

- Unpack, index, `len`, slice, `for`, `in`, `+`, `*`, and star arguments on
  a tuple keep their results.
- A Java method that takes an array still gets an array.
- A loop that makes and unpacks 10 million `tuple[int, int]` must not become
  more than 10% slower. If option A does, use option B.
- Run `touch Py2APK/stdlib` after each edit there, and confirm that the
  stdlib compiled. Until `compiler-rebuild-stamp` is done, a failed build can
  leave the old code in use with no message.
- A Java method that is new to `Py2APK/stdlib/py2apk.py` needs a row in
  `Py2APK/stdlib_cache.py`.
- No new dependency.

## Git Pin Points
- goal created: `7931c01`
