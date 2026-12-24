# Facts: No silent wrong answer when an int is too large

## Measured

2026-12-25, commit `7931c01`:
- `a = 2000000000; print(a + a)` prints `-294967296`. CPython prints
  `4000000000`. `docs/not-covered.md` says that an `int` has 32 bits.
- `print(9223372036854775808)` compiles with success. Then the JVM says
  `Could not find or load main class Main`.
- `print(3000000000)` is correct: the literal is a `long`.
- `def f(x: long = 5000000000)` and `def g(x: long = 2 ** 40)` fail with
  `unsupported default parameter type J`.
- After `object-number-equality`, `2 ** n` with `int` names, and an untyped
  result of more than 64 bits, still wrap.

## Constraints

- An `int` stays 32 bits. This goal does not add unlimited integers. They
  would change the type of each number, and the call of each Java method.
- `Math.addExact`, `subtractExact`, `multiplyExact`, and `negateExact` raise
  an error on overflow. ART and HotSpot make them fast. Measure this.
- Code that wants the wraparound, such as a hash, writes
  `(a * 31 + b) & 0xFFFFFFFF`. In CPython this has one correct result. When
  the mask is in the same expression, compute in `long` and give that result.
- Run `touch Py2APK/stdlib` after each edit there, and confirm that the
  stdlib compiled. Until `compiler-rebuild-stamp` is done, a failed build can
  leave the old code in use with no message.
- A Java method that is new to `Py2APK/stdlib/py2apk.py` needs a row in
  `Py2APK/stdlib_cache.py`.
- No new dependency.

## Git Pin Points
- goal created: `7931c01`
