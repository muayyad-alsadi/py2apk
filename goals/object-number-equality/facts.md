# Facts: Fix boxed numeric equality (`1 == 1.0`), `>2^53` int order, and wide int `pow`

## Measured

2026-12-24, discovered during the `math-special-floats`, `print-eval-order`,
and `set-comparisons` multi-model critiques:
- Boxed numeric equality (`object == object` for `1 == 1.0`, and `{1} == {1.0}`)
  returns `False` on the JVM vs `True` on CPython.
- `order` (`Py2APK/stdlib/py2apk.py:478`) compares `object` integers by
  converting to `double`, losing precision above `2**53`.
- `2**40` overflows 32-bit `int` and prints `0` (`print(math.pi, 2**40)` ->
  `3.1415927 0`).

## Constraints

- Boxed `Number` equality (`1 == 1.0`) and `order()` on `long` values above
  `2**53` match CPython without precision loss.
- Integer `**` overflow / wide `2**40` matches CPython (or widens to `long`).
- Run `touch Py2APK/stdlib` after editing `Py2APK/stdlib/py2apk.py`.
- No new dependency.

## Git Pin Points
- goal created: `d4331db`
