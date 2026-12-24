# Facts: Compare boxed numbers by exact value, and stop the wraparound of literal `**` and `<<`

## Measured

2026-12-25, commit `7931c01`, JVM and CPython:

| Program (`object` values, if not said) | JVM | CPython |
|---|---|---|
| `1 == 1.0`, both `object` | `False` | `True` |
| `[1] == [1]`, `(1, 2) == (1, 2)`, `b"a" == b"a"` | `False` | `True` |
| dataclass `P(1) == P(1.0)`, `P([1]) == P([1])` | `False` | `True` |
| `x: object = True; x == 1` | `False` | `True` |
| `float` 0.1 `==` `double` 0.1 | `False` | `True` |
| `nan == nan`, `nan > 1.0`, `nan >= 1.0` | `True` | `False` |
| `2**53 + 1 > 2**53` | `False` | `True` |
| typed `long` 2^53+1 `==` `double` 2^53 | `True` | `False` |
| typed `16777217 == 16777216.0` | `True` | `False` |
| `a == b == 1` | `False` | `True` |
| `{1} == {1.0}`, `{1: "a"} == {1.0: "a"}` | `False` | `True` |
| `1.0 in {1}`, `1.0 in {1: 7}` | `False` | `True` |
| `{1: 7}.get(1.0)` | `None` | `7` |
| `len({1, 1.0})` in a `set[object]` | `2` | `1` |
| `xs.index(1.0)`, `xs.remove(1.0)` on `list[object]` `[1]` | error | found |
| typed `[1, 2] == [1.0, 2.0]` | compile error | `True` |
| typed `[0.0] == [-0.0]` | `False` | `True` |
| `print(2 ** 40, 2 ** 31, 1 << 40)` | `0 -2147483648 256` | exact |
| `x: long = n * n`, `n = 100000` | `1410065408` | `10000000000` |
| untyped `2 ** 3`, `3 ** 39` | `8.0`, `4.05e+18` | exact `int` |
| untyped `0 ** -1` | `inf` | `ZeroDivisionError` |

## Current state

- `same` (`Py2APK/stdlib/py2apk.py`) already handles `1 == 1.0`. The
  compiler does not call it for two `object` values: `_equality_call` in
  `Py2APK/compiler_j/compare.py` uses it only when one static type is a
  number, or for two maps. Other pairs use `Object.equals`,
  `Arrays.equals`, or `Arrays.deepEquals`.
- `same` compares as `double`, does not treat a `bool` as 0 or 1, does not
  use `wide()` for a `Float`, and has no `Set` branch. `_same_entries` finds
  keys only with `containsKey`.
- `order` uses `Double.compare`. It loses digits above `2**53`, gives NaN a
  place, and puts `-0.0` below `0.0`.
- `int_pow` computes in `long`. `_emit_power` then adds `l2i`, because
  `_numeric_kind` returns `I`. `operate` sends each `**` to `Math.pow`.
- Java gives `1` and `1.0` different hashes, so a hash lookup never finds
  one from the other.
- 3 tests fail on `main` before this goal. `just-test-selector` repairs
  them: `test_float_mod_uses_floor_product`, `test_lowers_float_floor_div`,
  and `test_widened_values_on_the_jvm`.

## Decisions

- One exact number comparison serves `same` and `order`. It returns -1, 0,
  1, or 2. 2 means "no order" (NaN). With 2, `==` and all four order
  operators are `False`. `long` against `double` checks the range, then the
  whole part, then the fraction. Never cast the `long` to `double`.
- The primitive code for a typed `long` with a `double`, and an `int` with a
  `float`, uses the same rule. An `int` with a `double` is exact already.
- `_find_key(keys, key)` finds the stored form of a number. It tries the
  `Integer`, `Long`, `Double`, `Float`, and `Boolean` forms that have the
  same value. Each one is a hash lookup. Do not scan the set.
- An insert uses `_find_key` first, and keeps the key that is there, as
  CPython does: `{1, 1.0}` is `{1}`. This is needed only when the static key
  type is `object`, because other containers hold one form.
- A lookup calls `_find_key` only when the static key type is `object` or is
  different from the type of the value. All other lookups keep the direct
  Java call, so they do not become slower.
- `_compare_link_jump` must box both sides before it calls `same`. A change
  to `_equality_call` alone gave a `VerifyError` for `x == y == 1`.
- Typed `str == str` keeps `Object.equals`, and typed `int == int` keeps
  `if_icmp`.
- **`int` stays 32-bit.** A literal `**` or `<<` gives a `long` when the
  result needs it, and a compile error above 64 bits. `+ - * // % ** <<` and
  the bit operations compute in `long` when the place is a `long`.
  `c: int = 2 ** 3` and `xs[2 ** 2]` compile now and must still compile, so
  do not make each `int ** int` a `long`. `2 ** n` with `int` names can
  still wrap: the goal `int-range` has it.

## Constraints

- Run `touch Py2APK/stdlib` after each edit there, and confirm that the
  stdlib compiled. Until `compiler-rebuild-stamp` is done, a failed build can
  leave the old code in use with no message.
- A Java method that is new to `Py2APK/stdlib/py2apk.py` needs a row in
  `Py2APK/stdlib_cache.py`.
- No new dependency.

## Known limits (write them in `docs/not-covered.md`)

- `n in [n]` with the same NaN object is `True` in CPython, `False` here.
- An untyped `int` result of more than 64 bits wraps (`int-range`).
- Two lists of a static type never equal a tuple of the same type in
  CPython. Here they do. The goal `tuple-runtime-type` has it.

## Git Pin Points
- goal created: `d4331db`
