# Facts: Close the small gaps between the compiler and CPython in one pass

## Measured

2026-12-25, commit `7931c01` (part 7: `d6899ce`, part 8: `23ce50f`), JVM and
CPython. "Error" is a compile error. In part 8, `boxed(v)` returns `v` as an
`object`, and `xs` is a list that grew with `append`.

| Part | Program | Now | CPython |
|---|---|---|---|
| 1 | `pow(2, 5)`, `pow(3, 4, 5)` | error | `32 1` |
| 1 | `len(range(1, 10, 2))` | error | `5` |
| 1 | `min(xs, default=3)`, `xs` empty | error | `3` |
| 1 | `n = -1; 2 ** n` | `IllegalArgumentException` | `0.5` |
| 2 | `d.update(b=2)`, `d.update([("k", 1)])` | error | works |
| 2 | `dict.fromkeys(["a"], 0)` | error | `{'a': 0}` |
| 2 | `{1}.union({2}, {3})` | error | `{1, 2, 3}` |
| 2 | `frozenset([1, 2])` | error | works |
| 2 | `{None}`, `{None: 1}` | error | works |
| 2 | `{}.get("a")`, `{}.pop("a", 3)` | error | `None 3` |
| 2 | `print(d.keys(), d.values())` | `{'x'} [1]` | `dict_keys(['x']) dict_values([1])` |
| 2 | `print(d.items())` | `{x=1}` | `dict_items([('x', 1)])` |
| 3 | `A(1) < A(2)` with `__lt__`, or `order=True` | error | `True` |
| 4 | `a = 2000000000; a + a` | `-294967296` | `4000000000` |
| 4 | `print(9223372036854775808)` | compiles, then no `Main` class | the number |
| 5 | `P = D.pop("a")` at module level | error | works |
| 5 | `X: int = asyncio.run(f())` at module level | error | works |
| 5 | a nested `async def` uses `sem = asyncio.Semaphore(1)` | error | works |
| 5 | `from collections import OrderedDict` | traceback about `*args` | works |
| 6 | `(1, 2) in {(1, 2): "x"}` | `False` | `True` |
| 6 | `len({(1, 2), (1, 2)})` | `2` | `1` |
| 6 | `d.items() == {("x", 1)}` | `False` | `True` |
| 6 | `[1] == (1,)` | `True` | `False` |
| 6 | `print(("b", 2), (1,))` | `['b', 2] [1]` | `('b', 2) (1,)` |
| 7 | `P(1.5)`, a `@dataclass` with `x: double` | `VerifyError` | works |
| 7 | the same with `x: double = 1.5` or `x: double \| None` | `VerifyError` | works |
| 7 | `json.dumps(P(5))` with `x: long` | error | see "Decisions" |
| 7 | `P.from_json(text)` with `x: long` | error | see "Decisions" |
| 8 | `boxed([1]) + [2]`, `[0] + boxed([1])` | `ClassCastException` | `[1, 2] [0, 1]` |
| 8 | `boxed((1, "a")) + (2,)` | `ClassCastException` | `(1, 'a', 2)` |
| 8 | `boxed(b"a") + b"b"` | `ClassCastException` | `b'ab'` |
| 8 | `boxed([1]) * 2`, `boxed(xs) * 2` | `ClassCastException` | works |
| 8 | `boxed(xs) + "ab"` | adds `'a'` and `'b'` | `TypeError` |

`boxed(xs) + [3]` works now, and must stay.

A reviewer also reported `d.setdefault(k)` with no default. It is not tested
again.

## Decisions

**Calls.** `pow(a, b)` becomes `a ** b` in a processor. `pow(a, b, m)` uses
`BigInteger.modPow`, and the result has the sign of `m`. `len(range(...))`
makes no list. `default=` is used only for an empty input, also with `key=`
and a generator. `2 ** n` in a `float` or `double` place uses `Math.pow`.

**Dicts and sets.** `update(b=2)`, `union(a, b)`, and `fromkeys` are
processors in `Py2APK/compiler_j/passes`. `frozenset` has no `add`, equals a
set with the same items, and can be a key. The text of a view comes from its
static type.

**Order methods.** `a < b` calls `a.__lt__(b)`. With no such method, or with
`NotImplemented`, it calls `b.__gt__(a)`. The compiler adds one interface to
the class, so `order` finds the method on an `object` with no reflection.
`sorted` uses only `__lt__`. A dataclass with `order=True` compares its fields
as a tuple, and only with the same class.

**Large integers.** An `int` stays 32 bits, and there are no unlimited
integers. A literal above 64 bits is a compile error. `Math.addExact` and the
similar methods raise `OverflowError`. Use them if a loop of 100 million
additions becomes less than 10% slower. If not, add an option of
`py2apk compile`. `(a * 31 + b) & 0xFFFFFFFF` computes in `long`, because
hash functions need it.

**Module level.** The statement runs in `<clinit>`, one time, in the order of
the source. `asyncio.run` there can lock: a pool thread waits for the class to
load, and the class waits for the thread. If the coroutine is in the same
module, run the statement after `<clinit>`, or give a clear compile error. On
the UI thread, `async-pool` raises its error.

**Errors.** `compile_project` lets a `JasminCompilerError` of the index phase
go to its caller. Catch it in one place, and print one line with the file and
the line of the user. For an import that is not supported, this is the import
line.

**Tuples.** Two options. Measure both with a loop that makes and unpacks 10
million `tuple[int, int]`, and use the first one that is less than 10% slower:

- A: a class `py2apk.Tuple` with `equals`, `hashCode`, and `toString`.
- B: keep the arrays, and wrap a tuple only where it becomes an `object`, a
  key, or an item.

`(1, 2)` and `(1.0, 2)` are equal, so they need one hash. A Java method that
takes an array still gets an array.

**Dataclass fields.** The JVM checks the whole class when it loads. So a
wrong `from_json` breaks each use of the class, also in a program with no
JSON. `_json_getter` in `Py2APK/compiler_j/module.py` has no case for `D`, and
uses `getBoolean`. Use `getDouble` for `D`, with no `d2f`. A `long` field does
not fail, because `_DATACLASS_FIELD_TYPES` does not have `J`: the class then
has no `from_json`. Add `J`, with `getLong`. A `double` and a `long` take two
stack slots, but `_emit_dataclass_from_json` counts one for each field.
`from_json` and `json.dumps` of a dataclass are forms of Py2APK, not of
CPython, so compare them with a `float` or `int` field.

**Untyped sequences.** A list literal is a Java array, and only a list that
grows is an `ArrayList`. `_operate_container` in `Py2APK/stdlib/py2apk.py`
tests only for a `Collection` in `+`, and `*` has a case only for `str`. Use
`_is_sequence` for the test, and `as_array` for the items. `bytes` give
`bytes`, and need `bytes` on both sides. A list needs a list, so a `str`, a
dict, or a set on the other side is a `TypeError`. The result for tuples is
the tuple of part 6.

## Constraints

- Run `touch Py2APK/stdlib` after each edit there.
- A Java method that is new to `Py2APK/stdlib/py2apk.py` needs a row in
  `Py2APK/stdlib_cache.py`.
- No new dependency.

## Git Pin Points
- goal created: `7931c01`
- goal claimed: `9fbc834`
- goal first verification passed: `370ce6f`
- goal last verification passed: `370ce6f`
