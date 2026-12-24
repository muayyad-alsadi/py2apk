# Facts: Support `pow()`, `len(range(...))`, and `default=` in `min` and `max`

## Measured

2026-12-25, commit `7931c01`:
- `pow(2, 5)`: `unsupported builtin pow`.
- `len(range(1, 10, 2))`: `unsupported builtin len`.
- `min(xs, default=3)`: `min() accepts only values`.
- `n = -1; print(2 ** n)`: the program stops with `IllegalArgumentException:
  int ** a negative int is a float in Python`. CPython prints `0.5`.

## Constraints

- `pow(a, b)` has the same result and type as `a ** b`. `pow(a, b, m)` uses
  only whole numbers, never loses digits for a 64-bit `m`, and supports a
  negative `b` with the inverse. `BigInteger.modPow` does this. The result has
  the sign of `m`, as in Python.
- `len(range(...))` needs no list. Cover a negative step and an empty range.
- `default=` is used only for an empty input, also with `key=`. The input can
  be a generator, which is read one time.
- `2 ** n` with an `int` type stays an `int`. In a `float` or `double` place,
  use `Math.pow`, so a negative `n` works.
- Run `touch Py2APK/stdlib` after each edit there, and confirm that the
  stdlib compiled. Until `compiler-rebuild-stamp` is done, a failed build can
  leave the old code in use with no message.
- A Java method that is new to `Py2APK/stdlib/py2apk.py` needs a row in
  `Py2APK/stdlib_cache.py`.
- No new dependency.

## Git Pin Points
- goal created: `7931c01`
