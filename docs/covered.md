# Python that compiles

New to Py2APK? Start with [Android app snippets](snippets.md) for copy-paste
examples of UI events, `aiohttp`, remote images, files, permissions, GPS, and
third-party packages.

This page is the full reference of Python features and standard library
modules that compile. For current limits, see [not-covered.md](not-covered.md).
Write normal Python: the compiler finds the type of each value and stops only
when a type is not clear.

## Types that you do not write

```python
import asyncio

CITIES = {"Amman": (31.95, 35.93), "Cairo": (30.04, 31.24)}


class Page:
    def __init__(self, title: str) -> None:
        self.title = title
        self.views = 0
        self.tags = []

    def add(self, tag: str):
        self.tags.append(tag)
        return self


def main(args: list[str]) -> None:
    page = Page("Home").add("news")
    page.title = "Start"
    page.views += 1
    if page.tags:
        print(page.tags[-1], page.title)
    for city, (latitude, longitude) in CITIES.items():
        print(city, latitude, longitude)
```

- A parameter needs its type. A field, a local, a module constant, and the
  result of a function get theirs from the code. `[]`, `{}`, and `None` get
  their type from a later use.
- An annotation is necessary when the code gives no answer, as for a result
  that calls itself, or a field that only another class sets.
- `item.text = "x"` sets a field of any object, also through a call, an item,
  or another field.
- `if page:` works for each object. It uses `__bool__`, then `__len__`. An
  object without them is true when it is not `None`.
- `items[-1]` counts from the end, for a list, a tuple, a `str`, and `bytes`.
- `==` compares lists, dicts, sets, tuples, and dataclasses by value. A list
  and a tuple are never equal.
- A tuple is a value: it can be a key of a dict or an item of a set, and it
  prints as `('b', 2)`.
- Numbers compare by exact value, also in an `object`, in `T | None`, in a
  container, and as a key: `1 == 1.0 == True`, `[1] == [1.0]`,
  `{1: "a"}[1.0]`, and `{1, 1.0}` has one item in a `set[object]`.
- A list, a dict, or a set can mix types. An item with a mixed type is an
  `object`, as is a value from `json.loads`. Its methods, its operators, and
  its items work at run time. `isinstance` gives it a type, and so does a
  place with a type: `name: str = data["name"]`.
- `first, *rest = items` unpacks any sequence, also in a `for`. `f(*pair)`
  gives the items of a tuple to the parameters.
- `@property`, `@<name>.setter`, `@staticmethod`, `__str__`, `__repr__`,
  `__eq__`, `__hash__`, `__len__`, `__bool__`, `__getitem__`, `__setitem__`,
  `__contains__`, and `__iter__` work as in Python. Assigning to a read-only
  `@property` raises a compile error.
- `__lt__`, `__le__`, `__gt__`, and `__ge__` work with the operators, and with
  `sorted`, `min`, and `max`. When `a.__lt__(b)` is absent or returns
  `NotImplemented`, Python and Py2APK call `b.__gt__(a)`.
  `functools.total_ordering` and `@dataclass(order=True)` add the other
  methods.
- Sets support `|`, `&`, `-`, `^`, in-place `|=`, `&=`, `-=`, `^=`, and
  `pop`, `union`, `intersection`, `difference`, `symmetric_difference`,
  `issubset`, `issuperset`, `isdisjoint`, `update`, `intersection_update`,
  `difference_update`, and `symmetric_difference_update`. The methods accept
  any iterable. The operators need a set or a dict view on each side.
- `union`, `intersection`, `difference`, and their `_update` forms accept any
  number of iterables: `s.union(a, b)`.
- `frozenset(items)` makes a set that has no `add` and no other change. It
  equals a set with the same items, and it can be a key.
- `d.update(b=2)`, `d.update(pairs)`, `dict.fromkeys(keys, value)`, and
  `d.setdefault(key)` compile. `None` can be an item, a key, or a value.
- `|` and `^` on two item types give a `set[object]`: `{1} | {"a"}`.
- `d.keys()` is a live view. It supports `|`, `&`, `-`, `^` with any iterable
  on the other side, and `isdisjoint`. The result is a new set. So
  `s |= d.keys()` gives `s` a new set, as in Python. `d.items()` has the same
  operators, and its items are tuples. A view prints as in Python:
  `dict_keys(['a'])`.
- `(key, value) in d.items()`, and `sorted` and `",".join` on `d.keys()` and
  `d.values()`. `in d.items()` reads each pair, so `d.get(key) == value` is
  faster in a big dict.
- `d.popitem()` removes the last pair, and gives a tuple:
  `key, value = d.popitem()`. It walks the keys to find the last one, because
  older Android has no `lastEntry()`. A loop that empties a dict of 10000
  keys takes 0.24 seconds on a desktop JVM, and 1.1 seconds for 20000 keys.
- The operators `|`, `&`, `^`, and the methods `pop`, `popitem`, and
  `isdisjoint` also work on a value with no type.
- Growable lists support in-place slice assignment (`items[i:j] = values`)
  and slice deletion (`del items[i:j]`).

The names of Java methods stay available. An interface method can be a
`lambda` or a method when the argument count matches one method. The other
methods of the interface return immediately. A body with several statements is
still a named class.

## Class, field, and method

The public Android SDK needs no `deps.txt` line. `Activity`, `Bundle`,
and `TextView` are in the platform jar for this project's
`targetSdkVersion`. `py2apk build` downloads that jar. The Java packages
shipped in that same SDK, such as `java.lang` and `java.util`, come
with it. AndroidX is not in that jar. Add it as a library line.

```python
from android.app import Activity
from android.os import Bundle
from android.widget import TextView

class MainActivity(Activity):
    status: TextView

    def onCreate(self, state: Bundle) -> None:
        super().onCreate(state)
        self.status = TextView(self)
        self.status.setText("Waiting")
```

A field is an annotated name with no initializer. Assign it in
`onCreate` or `__init__`. One base is allowed. If that base is an
interface, the class implements it.

A class `__init__` can call `super().__init__(...)` as its first
statement to invoke the direct Java or project base constructor. A
docstring can come before it. Its arguments cannot use `self`. When
that call is present, the compiler omits the implicit no-arg
`super().__init__()`. Constructor lookup inspects only the direct base
class; inherited constructors are not searched. Project base calls
support positional arguments, keyword arguments, and the default values
of the base, including dataclass defaults. A generated default
constructor or an explicit `__init__` without a first-statement
`super().__init__(...)` needs a direct base that accepts zero arguments.
A project base accepts zero arguments when each parameter has a default
value. In any other place, `super().__init__(...)` is an
error at that line. This includes a later statement, a lambda, a nested
function, a generator, and an async function. `super(Cls, self).__init__`
is also an error.

`@dataclass` (also `@dataclass()` and `@dataclasses.dataclass` after
`from dataclasses import dataclass` or `import dataclasses`) lowers at
compile time without compiling host `dataclasses.py`. Annotated `str`,
`int`, `long`, `float`, `double`, and `bool` fields may have zero or more
trailing literal defaults (including unary `-` on numbers). Function
parameters accept the same defaults. A field can also be
`str | None`, `int | None`, `float | None`, or `bool | None`, and its
default can be `None`. The compiler emits `<init>`
assigning each field, keeps normal user methods, and fills omitted
trailing defaults on both positional and keyword constructor calls.
Each basic `@dataclass` also gets a static `from_json(text: str)`
constructor backed by `org.json.JSONObject` (omitted or `null` keys
use the recorded default). For a field `T | None`, a `null` key gives
`None`, as in Python, and an omitted key without a default is an error.
`json.dumps` writes `None` as `null`. `json.dumps` (and `from json import dumps`)
serializes a basic `@dataclass` via `org.json.JSONObject`, with
optional `indent: int`. Each other value goes to the packaged `json` module.
A field can also be a list, a dict, or another class, with
`field(default_factory=list)`. Such a class has no `from_json`.
`__post_init__` runs at the end of the constructor. With `order=True`, `<`,
`<=`, `>`, and `>=` compare the fields as a tuple, and only with an object of
the same class.

The Python spelling of these calls compiles too, and a type checker knows
it. `json.dumps(asdict(letter))` is `json.dumps(letter)`, and
`Letter(**json.loads(text))` is `Letter.from_json(text)`.

```python
class RefreshClickListener(View.OnClickListener):
    activity: MainActivity

    def __init__(self, activity: MainActivity) -> None:
        self.activity = activity

    def onClick(self, view: View) -> None:
        self.activity.requestLocation()
```

`pass` and a bare `return` are legal. A method may also `return` a
value of its annotated type. One class per file is the style used by
the templates. The compiler also accepts several classes in one file,
and a file that is only functions.

Project functions, instance methods, explicit `__init__` constructors,
`async def` functions and methods, generators, async generators, and
`@contextmanager` callables support trailing literal default parameter
values. Supported literal types are `int`, `float`, `bool`, and `str`
(including unary `-` on `int` and `float`), and `None` for `T | None`. Project call sites fill
omitted trailing positional arguments and missing keyword arguments in
parameter order, including filling an earlier default when a later
keyword is supplied. Defaults are not applied to Java catalog methods
or lambdas. A class with no `super().__init__` call runs the
constructor of its project base with that base's default values. The
compiler rejects the class when a base parameter has no default.

`while` compiles. Its test is the same `bool` or `int` condition as
`if`, including `<`, `<=`, `>`, and `>=` on `int`. `while else` runs
only when the loop ends without `break`. `a + b`, `a - b`, `a * b`,
`a / b`, `a // b`, and `a % b` compile when both sides are `int` or
`float`. `/` is true division and returns `float`, including `count / 2`.
`//` and `%` round down, as in Python, also for negative numbers. `a ** b`
compiles too. `a, b = b, a + b` evaluates the right side first.

`**` and `<<` on literals have the type of the result. `2 ** 3` is an `int`,
and `2 ** 40` is a `long`. A literal or a constant result of more than 64 bits
is a compile error. In a place that holds a `long`, int arithmetic runs in 64
bits, so `area: long = width * height` does not wrap around. In a place that
holds a `float` or a `double`, `2 ** n` is a real number, so a negative `n`
works. `pow(a, b)` is `a ** b`, and `pow(a, b, m)` gives the power modulo `m`.

An `&` with a mask literal of 32 bits or more computes its left side in
`long`. So a hash function gives the number of CPython:

```python
value = (value * 31 + ord(mark)) & 0xFFFFFFFF
```

`py2apk compile --checked-int` and `py2apk build --checked-int` raise
`OverflowError` when `+`, `-`, `*`, `**`, `<<`, or a unary `-` on an `int` or a
`long` does not fit. Without the option, the result wraps around. The option
is not the default, because a loop of 100 million additions was 24% slower
with it on a desktop JVM. [Python that does not compile](not-covered.md) lists
what it does not check.

`|`, `&`, `^`, `~`, `<<`, and `>>` compile on `int`.

`+=`, `-=`, `*=`, `/=`, `//=`, and `%=` compile on a local, a field, and an
item. Growable `list` targets (`a += b`, `a *= n`, fields, subscripts, and
`nonlocal`/`global` lists) mutate in place so aliases see the change; tuples,
`bytes`, `str`, numbers, and `list[T]` array parameters rebind as before.
`d1 | d2` merges two dicts into a new `LinkedHashMap` (including `{}` and
runtime `object | object` values), and `d1 |= d2` mutates dicts in place via
`Map.putAll` (with `@property` setter store-back). `items[next_index()] += 1`
evaluates the receiver and index one time.

Locals first assigned inside `try`, `with`, `except`, `else`, `finally`,
`if`, or loop bodies are initialized once at method entry so loop-carried
locals keep their values across passes and pass JVM verification. The
compiler emits a warning when a conditionally born local may be read before
assignment.

Functions, methods, constructors, `@staticmethod`, `async def`, generators,
and nested `def` support `*args` (as `tuple[T, ...]`), `**kwargs` (as
`dict[str, T]` preserving call order), keyword-only parameters (`*`),
positional-only parameters (`/`), folded constant defaults (`LIMIT`,
`60 * 60`, `(1, 2)`), and non-literal module values and call defaults
evaluated once in `<clinit>`. Call arguments evaluate left-to-right in
source order.

Module-level immutable string constants work as templates and format specs in
`FMT.format(...)`, `FMT.format_map(...)`, `PCT % ...`, `format(x, SPEC)`,
and `f"{x:{SPEC}}"`.

Sync generators implement `java.lang.AutoCloseable` and support `close()`,
`throw(exc)`, `except GeneratorExit`, `contextlib.closing`, `yield from`
close propagation, and automatic close of temporary generators on early exit
from `for`. Async generators support `await agen.aclose()`,
`contextlib.aclosing`, and automatic close of temporary async generators on
early exit from `async for`. `KeyError` is separate from `StopIteration` so
it propagates out of generator loops.

`X | None` is a type when `X` is a class, a `str`, a list, or a dict. It is
the same Java type as `X`, because each Java reference can be null. It also
works inside `list[str | None]` and `dict[str, str | None]`. `return None`
compiles for such a result, and `append(None)` for such a list.

`dict[K, V]` is the type `LinkedHashMap` for a parameter, a field, a local,
and a result.

`int | None`, `float | None`, and `bool | None` are `Integer`, `Float`, and
`Boolean` in Java. `double` and `long` work in the same way. A value of this
type is a number where the code needs a number. If it is `None` there, Java
raises `NullPointerException`, so test it first. A plain `int` is the Java
`int`, which cannot be `None`.

## Constants

These literals compile:

```python
count = 1
wide = 40000
ratio = 1.5
label = "hello"
ready = True
missing = None
names = ["a", "b"]
```

`1` is a Java `int` (32 bits). `1.5` is a Java `float`, not a
`double`. `True` and `False` are Java `boolean`. `None` is `null`.
A string is a `java.lang.String`.

Module-level annotated literal constants compile to
`public static final` fields initialized in `<clinit>`. Supported types
are `int`, `bool`, `float`, `str`, and `bytes` (including unary `-` on
`int` and `float`). Same-module reads (`NAME`), attribute reads
(`mod.NAME`), and `from mod import NAME` (including `as` aliases) emit
`getstatic`.

A module-level name can also get the result of a call, such as
`FIRST = STOCK.pop("a")` or `SIZE: int = asyncio.run(measure())`. The call runs
one time, in `<clinit>`, in the order of the file. A coroutine of the same
module is a compile error there: its thread waits for the class, and the class
waits for the thread. Put the coroutine in another module, or call
`asyncio.run` in a function.

A list or dict with one element type keeps that type. With more types, its
items are `object`. A constant list that is created and used on the same line is an array. Nothing is stored, so there is
no `ArrayList` and no `toArray`.

```python
self.requestPermissions(
    ["android.permission.ACCESS_COARSE_LOCATION"],
    1,
)
```

That argument is a `String[]`. `[1, 2, 3]` in the same position is an
`int[]`, and `[True]` is a `boolean[]`.

A stored list stays an array when this method does not change it.
`items = ["a", "b"]` is a `String[]`, and `len(items)` is
`arraylength`. `numbers = [1, 2, 3]` is an `int[]`.

```python
values = ["a", "b"]
values.append("c")
self.requestPermissions(values, 1)
```

`append` means the list can change, so `values` is an `ArrayList`.
`append` is `add`. The permission method wants a `String[]`, so the
call copies the list with `toArray`. A stored list passed to a method
that does not take an array, saved on a field, or captured by a
`lambda`, is an `ArrayList` for the same reason.

`{"a": 1}` is a `LinkedHashMap`. Keys share one type and values share
one type. `put` returns the previous value, and the literal discards
it. `HashMap` would drop insertion order, so the literal does not use
it. A tuple is an array, the same as a list literal, while it stays in a name,
a field, a parameter, or a result. So unpacking a tuple makes no new object.
Where a tuple becomes an `object`, a key, or an item of a list, a set, or a
dict, the compiler puts the array in a `py2apk.Tuple`, which has `equals`,
`hashCode`, and the text of Python. So `[(1, 2)]` is a `py2apk.Tuple[]`. A Java
method that takes an `int[][]` needs `[[1, 2]]`.
`{"a", "b"}` is a `HashSet`. Elements share one type, and each one is
`add`. A primitive element is boxed. `len` and an `if` test use
`size`. A set is not an array. `bytes` and `b"..."` literals compile to
a Java `byte[]` (`[B`); an index read masks `baload` with `sipush 255`
and `iand` to an `int` in `0..255`, and `len` and `if` use
`arraylength`. `bytes` slicing (`data[:n]`, `data[i:j]`, `data[:]`,
`data[-n:]`, `data[::k]`, `data[::-1]`) returns a new `byte[]` (`[B`)
using `py2apk/slice_start` and `py2apk/slice_stop`, emitting
`java.util.Arrays.copyOfRange([BII)[B` for step `1` and a byte gather
loop for other steps. `data.decode("utf-8")` (default `errors="strict"`)
and `data.decode("utf-8", errors="replace")` decode UTF-8 to `str` using
`java.nio.charset.CharsetDecoder` with `CodingErrorAction.REPORT` or
`CodingErrorAction.REPLACE`; case-insensitive UTF-8 literal aliases
(`"utf-8"`, `"UTF-8"`, `"utf8"`, `"utf_8"`) are normalized to `"UTF-8"`.
Slices compose directly with `.decode(...)`.

`print()`, single-argument `print(x)` (`int`, `long`, `float`, `double`,
`bool`, `str`, `None`, and Java objects), and multi-argument
`print(a, b, ...)` lower to `java.lang.System.out` (`PrintStream.print`
and `PrintStream.println`). `sep=`, `end=`, and `print(*items)` work. `bool`,
`None`, lists, tuples, sets, dicts, and dict views print as in Python.

`import` and `from ... import` statements inside module functions and
class methods (including constructors, generators, `@contextmanager`
functions, and nested `if`, `for`, `while`, `try`, and `with` blocks)
resolve with the same rules as top-level imports, including `as` aliases
and multi-name imports.

`gzip.decompress(data: bytes) -> bytes` and
`gzip.compress(data: bytes) -> bytes` compile from `Py2APK/stdlib/gzip.py`
(`java.util.zip.GZIPInputStream` and `java.util.zip.GZIPOutputStream`)
for both `import gzip` and `from gzip import decompress, compress`.

`bytes` also has `+`, `==`, `for`, and `partition`. `text.encode()` gives
UTF-8 `bytes`. A mixed tuple is an `Object[]`, and the compiler keeps the
type of each item. A complex number does not compile.

## for

`for name in sequence` compiles when `sequence` is an array, an
`ArrayList`, a slice of either, or a generator. The name receives the
element type. A list literal is an array, so this visits each string:

```python
for item in ["abc", "def"]:
    pass
```

A slice expression copies. Step `1` on `str` is `substring`. Step `1`
on an array is `Arrays.copyOfRange`. An `arraylist:` slice builds a
new `ArrayList`. `for` over a slice still walks in place and does not
copy. The bounds are `invokestatic py2apk/slice_start` and
`slice_stop`, which follow `slice.indices`. A negative index counts
from the end, and a negative step walks backward. `items[::-1]` visits
the array from the last element to the first. A missing step is `1`.
A step of `0` is an error. `items[0]` compiles. `taken = items[:10]`
copies that prefix.

```python
for item in items[-2::-1]:
    pass
```

A generator loop calls `next` and stops when that call throws
`java.util.NoSuchElementException`. That exception is the lowering of
`StopIteration`. The loop body is outside the catch, and the test is
not `hasNext`. The earlier `java.lang.NoSuchElementException` spelling
in the synchronous generator stop and `for` catch is fixed.

`break` leaves the innermost loop. `continue` starts its next
iteration. On an index `for`, that iteration still adds the step.
`for else` runs only when the loop ends without `break`.

```python
from itertools import islice

def fibonacci() -> int:
    yield 1
    yield 1
    a = 1
    b = 1
    while True:
        a, b = b, a + b
        yield b

def show() -> None:
    for value in islice(fibonacci(), 10):
        pass
```

`fibonacci` is a module function. `while True` stays inside it.
`islice(source, stop)` yields that many values and then stops, so
this `for` does not run forever. `range(stop)`, `range(start, stop)`,
and `range(start, stop, step)` yield `int`s the same way. A same-type
tuple such as `(1, 2, 3)` is an array. `for a, b in pairs` compiles
when `pairs` is an array of those arrays. Each slot is stored in its
own local.

`enumerate(sequence, start=0)` compiles as the sequence of a `for` or of a
comprehension. It needs two targets, and the item can be a tuple of names:

```python
for number, (name, city) in enumerate(people, start=1):
    print(f"{number}. {name}, {city}")
```

## Comprehensions

A list, set, or dict comprehension compiles, with many `for` and `if`
parts. The sequence of each `for` follows the rules above. The names that
it defines do not exist after it, as in Python.

```python
squares = [x * x for x in range(10) if x % 2 == 0]
lengths = {name: len(name) for name in names}
first_letters = {name[:1] for name in names}
```

A list comprehension gives an `ArrayList`, a set comprehension a
`HashSet`, and a dict comprehension a `LinkedHashMap`. Where the program
needs a `list[T]` array, the compiler copies the `ArrayList` to one.

A generator expression compiles both in fused calls (`join`, `sorted`, `list`,
`tuple`, `set`, `dict`, `sum`, `any`, `all`, `min`, `max`, `extend`, and
`asyncio.gather`) and as a value (`g = (x * 2 for x in items)`, `for y in (...)`,
`return (...)`, or as a function argument). `enumerate(items, start=k)` also
compiles as a value as well as fused in `for` and comprehensions.
`list(sequence)` makes a new list from a sequence or a generator.

Nested functions (`def`, `async def`, and nested generators inside functions or
methods), `nonlocal`, module-level `global` (`int`, `str`, `float`, `bool`,
`long`, `double`, `bytes`, `object`, class objects, `T | None`, `list[T]`,
`dict[K, V]`, and `set[T]`), lambdas with default arguments (including
loop-capture `lambda i=i: ...`, local multi-arity calls, and nested `def`
defaults used as values), and lambdas that capture reassigned locals,
parameters, or loop variables also compile.

## in and not in

`x in container` compiles for a `str`, an array, an `ArrayList`, a tuple, a
set, a dict, a Java `Collection` or `Map`, and a generator. A dict looks for
the key. A generator stops at the first equal value. A chained test such as
`1 < x in items` is rejected.

## Regular expressions

`import re` compiles `Py2APK/stdlib/re.py`, which changes a Python pattern
to a `java.util.regex` pattern at run time. So a pattern and a replacement
can be any `str`, not only a literal.

```python
import re

def user_of(line: str) -> str | None:
    found = re.search(r"(?P<user_name>\w+)@(\w+)", line, re.I | re.M)
    if found is None:
        return None
    return found["user_name"]
```

- Functions: `compile`, `match`, `search`, `fullmatch`, `sub`, `split`,
  `findall`, `finditer`, and `escape`. `Pattern` has the same methods, without
  `escape`. Its `match`, `search`, `fullmatch`, `findall`, and `finditer` also
  take `pos` and `endpos`.
- `Pattern` fields: `pattern`, `flags`, `groups`, and `groupindex`. Read
  `groupindex` with `in` or with `.get(name)`:
  `number: int | None = p.groupindex.get("user_name")`.
- `Match` is a copy of one result: `found[n]`, `group(n)`, `start(n)`, `end(n)`,
  `expand(template)`, `groupdict(default)`, `string`, `re`, `pos`, and
  `endpos`. `n` is a number or a name. A group without a match is `None`, and
  its offsets are `-1`.
- `if found:` is true for a match. `finditer` works in a `for`, in
  `enumerate`, and in a comprehension.
- Flags: `I`, `M`, `S`, `X`, `A`, `U`, and their long names. Join them with `|`.
- `\d`, `\w`, `\s`, and `\b` follow Unicode, and only `\n` ends a line, as in
  Python. The patterns use no API newer than Android 5.
- Bad syntax raises `re.error`. Its `msg` field and `str(error)` have the
  reason.

Each module function translates its pattern again. In a loop, call
`re.compile` one time before the loop. `py2apk check` uses the types of
CPython, so it does not know which parts are missing here.

## try, raise, and with

`try` is a `.catch`. `except Error as error` catches that class and
stores it in `error`. A bare `except` catches `java/lang/Throwable`.
`else` runs only when the body throws nothing. `finally` runs one time
on each way out: the end, an error in the body, in an `except`, or in
`else`, and a `return`, `break`, or `continue`. `return` evaluates its
value first. `with` calls `__exit__` on the same ways out. The compiler
emits the cleanup code again for each one, outside the protected range.
When one `try` is in another, the inner `except` is first. `except (A, B)` emits one `.catch` per
type and one shared handler. One type, including `(A,)`, stores that
class. Different types store `java/lang/Throwable`. An empty tuple and
a nested tuple are rejected.

`raise Error()` evaluates the throwable and emits `athrow`. A bare
`raise` reloads the active handler. Outside a handler it is an error.
`raise Error() from other` writes `other` to the `cause` field, then
throws. `error.cause` reads that field.

```python
from py2apk import Error

def read() -> Exception:
    try:
        raise Error()
    except Error as error:
        return error.cause
    return Error()
```

`with` calls `__enter__`, then the body, then `__exit__`. The class
does not implement `AutoCloseable`. `__exit__` receives null, the
thrown value or null, and null. There is no traceback. A `True`
result suppresses the exception.

```python
from java.lang import Throwable

class Resource:
    def __enter__(self) -> Resource:
        return self

    def __exit__(self, exc_type: Throwable, exc_value: Throwable, traceback: Throwable) -> bool:
        return False

def use() -> None:
    with Resource() as item:
        pass
```

`@contextmanager` is the one decorator that compiles. The function
yields once. Code before the yield is `__enter__`. Code after it,
including a `finally`, is `__exit__`. `with` receives the yielded value.
The return annotation is `Iterator[T]`, as in Python, or the yielded type
`T` itself. A local that is set before the yield is not known after it.
Pass such a value as a parameter.

```python
from collections.abc import Iterator
from contextlib import contextmanager, closing, nullcontext, suppress
from java.lang import AutoCloseable
from py2apk import Error

@contextmanager
def resource() -> Iterator[int]:
    try:
        yield 1
    finally:
        pass

def show() -> None:
    with resource() as value:
        pass
    with nullcontext():
        pass
    with suppress(Error):
        pass
```

`closing` calls `close` on an `AutoCloseable`. `nullcontext()` passes
null, which `__enter__` returns. `suppress(Error)` catches that class
and continues. `suppress(Error, Exception)` catches both.

## Imports of Python modules

`import foo` and `from foo import name` compile the first file found:

1. `src/foo.py` or `src/foo/__init__.py` in the project
2. `Py2APK/stdlib/foo.py`, the packaged fallback
3. the host CPython `.py` of the same name

A Java import such as `from android.view import View` stays a class
reference. A dotted import binds both the full dotted name and the last
segment, so `import urllib.parse` supports both `urllib.parse.quote` and
`parse.quote`. `cast(Sub, value)` emits `checkcast` for valid reference
downcasts and still rejects unrelated types. Module-level functions are
`static` methods on a class named after the module.

`Py2APK/stdlib/*.py` holds those fallbacks and the helpers
the Jasmin compiler calls. `py2apk.slice_start`, `py2apk.slice_stop`, and
`py2apk.chr` are the helpers. `chr` in any other module is
`invokestatic py2apk/chr`. The `newarray char` sequence stays inside
`py2apk.chr`. Setup and compile keep Jasmin for this tree in
`~/.cache/py2apk/stdlib_j/`, rebuilt when the `stdlib` directory or any
`.py` in it is newer. After editing a file under `Py2APK/stdlib/`,
touch that directory.

The fallback covers `itertools` (`count`, `repeat`, `islice`),
`bisect`, `fnmatch`, `html.escape`, `json` (`loads`, `dumps`,
`JSONDecodeError`), `asyncio`, `ssl`, `urllib.parse` (`quote`, `quote_plus`,
`unquote`, `unquote_plus`, `urlencode`, `urlsplit`, `urlparse`), `urllib.request` (`urlopen`), `socket` and
`_socket` (`AF_INET`, `AF_INET6`, `SOCK_STREAM`, `SOCK_DGRAM`,
`inet_aton`, `inet_ntoa`, `gaierror`, `socket`), `textwrap.shorten`,
`shlex.split`, `colorsys.rgb_to_y`, `calendar` (`isleap`, `weekday`),
`re`, and `fractions` (`gcd`, `Fraction`).

`socket` overrides the host CPython wrapper and delegates to `_socket`,
which calls `java.net.InetAddress` and `java.net.Socket`.
`inet_aton(ip)` validates four decimal IPv4 octets (`0..255`) and
returns 4 `bytes`; `inet_ntoa(packed)` validates 4 `bytes` and returns
`str`. `gaierror` (re-exported from `_socket`) extends
`java.net.UnknownHostException` with a `str` message constructor.
`socket.socket` supports `with` (`__enter__`/`__exit__`) and provides
`connect(host, port)`, `send(data)`, `recv(size)`, `close()`, and
`settimeout(seconds)` (positive `int` seconds, `1..2147483`).

`urllib.request.urlopen(url, timeout=0)` opens one blocking HTTP or
HTTPS GET on `java.net.HttpURLConnection`, sets connect and read
timeouts via `setConnectTimeout(timeout)` and `setReadTimeout(timeout)`
before `getResponseCode()`, sends `Accept-Encoding: identity`, and
returns an `HTTPResponse` with `headers.get(name)` (returning `None`
when absent), `read() -> bytes` (buffered and closed in `finally`),
`status`, `getcode()`, `url`, `geturl()`, `close()`, and `with`
(`__enter__` / `__exit__` calling `disconnect()`). `timeout` is in
milliseconds (not CPython seconds); `0` means no timeout, and negative
values keep Java `URLConnection` behavior. Non-HTTP URLs and
HTTP status codes of 400 or higher raise `java.io.IOException`. On
Android, apps need `android.permission.INTERNET`, must call `urlopen`
off the main thread (`NetworkOnMainThreadException`), and face
cleartext `http://` blocks on API 28+.

`islice(source, stop)` yields `stop` values
from a generator. `bisect_left` takes the array and the exclusive
bounds. `*args` is not part of this subset.

`import math` aliases `java/lang/Math` for the allow-list. Results are
`double`. `radians`, `degrees`, and `fabs` are the renames
(`toRadians`, `toDegrees`, `abs`). A project `src/math.py` wins over
that alias. `time.time` and `time.sleep` are the packaged fallback.
`time.time` is `l2f` of `currentTimeMillis` divided by `1000.0`, so it
is `float`, not `double`. `time.sleep` takes `int` seconds.

## Generators

A method or a module-level function that contains `yield` is a
generator. `-> T` is the element
type, for any annotation the method could already use. `-> Iterator[T]`
is the same element, and so are `-> Generator[T]` and
`-> Generator[T, None, None]`. `collections.abc.Iterator` is
`java.util.Iterator`.
`-> None` is
rejected. The call returns a synthetic class that implements
`java.util.Iterator`, and the body runs on `next`, not at the call.

```python
class Fib:
    def fibonacci(self) -> int:
        a = 1
        b = 1
        yield a
        yield b
        while True:
            a, b = b, a + b
            yield b

    def start(self) -> None:
        it = self.fibonacci()
        value = it.next()
```

`it` is that class, not `int`. `next` is erased to `Object`. An `int`
element is boxed with `Integer.valueOf` and unboxed with `intValue`.
A `str` or other reference is returned as-is and `checkcast` back to
`T`. `hasNext` stays true until a bare `return`, the end of the method,
or an uncaught exception sets the generator to finished (`$state = -1`).
The next `next` then throws `java.util.NoSuchElementException`. `Stream`
is a later wrapper around this iterator, not the class `fibonacci`
returns.

Generators and async generators support `try`/`except`/`finally`,
`with`, `contextlib.suppress`, anonymous and reused handler names
(including shadowing a parameter or outer local), and `yield from` in
synchronous generators. Generator locals are saved by slot across
`yield` and loaded once at method entry before `lookupswitch`. Pausing
at a `yield` inside `try`/`finally` or `with` does not run cleanup;
cleanup runs once when leaving the block. `yield` inside `finally` is
rejected in generators, async generators, and `@contextmanager`
functions.

## Libraries

A library outside that SDK is one line in `deps.txt` at the project
root. `templates/weather_okhttp_gson/deps.txt` names OkHttp and Gson:

```text
com.squareup.okhttp3:okhttp:4.12.0
com.google.code.gson:gson:2.11.0
```

The form is `group:name:version`. It is one published release, not a
pip specifier. `>=`, `~=`, `latest`, `+`, and `[2.10,2.12)` are not
accepted.

`com.google.code.gson:gson:2.11.0` is three fields:

* `com.google.code.gson` is the publisher. The dots are directories.
* `gson` is the library name.
* `2.11.0` is the exact release to download.

The import is the Java package inside the jar, not the publisher.
OkHttp is declared as `com.squareup.okhttp3:okhttp:4.12.0` and imported
as `from okhttp3 import OkHttpClient`. Gson is declared as
`com.google.code.gson:gson:2.11.0` and imported as
`from com.google.gson import Gson`.

The version you may write is a directory name on Maven Central:

```text
https://repo1.maven.org/maven2/com/google/code/gson/gson/
```

`2.11.0` is one of those names. The newest stable name is the
`<release>` value in `maven-metadata.xml` in that same directory.
`<latest>` can be a snapshot. Copy `<release>` into the third field.
A greater version is a higher name from that listing. A smaller version
is a lower name, such as `2.10.1`, and only if that directory exists.
`py2apk` does not choose a range or the newest upload. Skip names that
end in `-SNAPSHOT`.

Google Maven and Maven Central are already searched. A library that
lives somewhere else needs its repository on the line above it:

```text
--extra-index-url https://jitpack.io
com.github.PhilJay:MPAndroidChart:v3.1.0
```

A `#` starts a comment. After editing `deps.txt`, run
`py2apk fetch_jars`. That downloads each line, the runtime jars it
needs, and rebuilds `jars.db`, which lists the jars whose methods the
compiler can call. `py2apk build` does this download when `jars.db` is missing.
It does not repeat it only because `deps.txt` changed.

## requests

`import requests` compiles and runs on the JVM and on Android. The
module is packaged. It uses `java.net.HttpURLConnection`, so it needs no
JAR. It blocks the thread until the answer comes, as CPython does.

```python
import requests

def main(args: list[str]) -> None:
    session = requests.Session()
    session.headers.update({"Accept": "application/json"})
    response = session.get("https://example.com/items", params={"page": 2}, timeout=10)
    if response.ok:
        print(response.json()["count"])
```

- Calls: `request`, `get`, `post`, `put`, `patch`, `delete`, `head`,
  `options`, and `session()`. `Session` has the same methods.
- Arguments: `params`, `data`, `json`, `headers`, `timeout` (seconds, with
  no value for no limit), `allow_redirects`, `cookies`, `auth=(user,
  password)`, `files` (multipart in memory), and `proxies`.
- `Session` keeps cookies in a per-session `java.net.CookieManager`.
- `Response`: `status_code`, `reason`, `ok`, `url`, `headers`, `history`,
  `content`, `encoding`, `text`, `json()`, `raise_for_status()`,
  `close()`, and `with`.
- Redirects are followed by `requests`, up to 30. The codes are 301,
  302, 303, 307, and 308.
- Exceptions work from `requests` and from `requests.exceptions`. Use
  `requests.exceptions.MissingSchema` in code that also runs on CPython.
- `patch` works on Android. On the JVM it raises `RequestException`.
- `base64.b64encode` and `base64.b64decode` compile from `Py2APK/stdlib`
  without `java.util.Base64` (API 21 safe).

On Android:

- The manifest needs `android.permission.INTERNET`.
- A call on the main thread raises `NetworkOnMainThreadException`. It is
  not a `RequestException`. Call `requests` in an `async def` instead.
- Android 9 and later block `http://` by default. Use `https://`.
- With no `timeout`, a call can wait with no end.

## aiohttp

`import aiohttp` compiles and runs on the JVM and on Android. The module is
packaged in `Py2APK/stdlib/aiohttp.py`. It is an HTTP/1.1 client on the NIO
streams of `Py2APK/stdlib/asyncio.py`. The HTTP/1.1 rules (status line,
header limits, body length, chunk size) are in the private module
`Py2APK/stdlib/_http1.py`, which does no I/O.

- Module level: `request(...)` (returns an async context manager; `await
  aiohttp.request(...)` is a compile error, as in CPython). There are no
  module-level `get`, `post`, `put`, `patch`, `delete`, `head`, or `options`.
- `ClientSession(base_url=None, headers=None, cookies=None, auth=None,
  timeout=None, raise_for_status=False, connector=None, trust_env=False)`
  with `request`, `get`, `post`, `put`, `patch`, `delete`, `head`
  (`allow_redirects=False`), `options`, `ws_connect`, `headers`, `closed`,
  `await close()`, and `async with`. Session requests support both
  `async with session.get(url) as resp:` and `resp = await session.get(url)`
  (and `asyncio.gather`).
- `TCPConnector(limit=100, limit_per_host=0, ttl_dns_cache=10,
  keepalive_timeout=15.0, force_close=False, ssl=None)` pools keep-alive
  NIO connections, evicts idle sockets on EOF via the shared `Selector`,
  and retries once on a stale idle socket for idempotent methods only.
- `ClientTimeout(total=300.0, connect=None, sock_read=None,
  sock_connect=None)`. `None`, `0`, and negative values mean no limit.
  `total` runs across redirects until the response body finishes.
- `ClientResponse`: `status`, `reason`, `ok`, `url`, `method`, `headers`
  (case-insensitive with `getall`), `cookies`, `content_type`, `charset`,
  `history`, streaming `content` (`read`, `readany`, `readline`,
  `readexactly`, `readuntil`, `iter_chunked`, `iter_any`, `iter_lines`,
  `at_eof`, `async for`), lazy-cached `await read()`, `await text()`,
  `await json()`, streaming `gzip`/`deflate` decompression, `data=` async
  generator chunked uploads, `release()`, `close()`, `raise_for_status()`,
  and `async with`.
- WebSockets (`ws://` and `wss://`): `session.ws_connect(...)` returns a
  `ClientWebSocketResponse` (`send_str`, `send_bytes`, `send_json`,
  `receive`, `receive_str`, `receive_bytes`, `receive_json`, `ping`,
  `pong`, `close`, `async for`, `heartbeat`, `protocols`, `close_code`,
  `max_msg_size`), with `WSMsgType`, `WSMessage`, and
  `WSServerHandshakeError`.
- `BasicAuth(login, password="")` and `FormData` with `add_field(name,
  value, filename=None, content_type=None)`.
- Cookies persist per `ClientSession` for hostnames and are not stored for
  IP-address hosts, matching CPython `aiohttp`. HTTP proxies and HTTPS/WSS
  `CONNECT` tunnels (via `start_tls`) are supported; pass `trust_env=True`
  to read proxy environment variables and Android system proxy properties.
- Redirects follow CPython `aiohttp` rules (limit 10, `TooManyRedirects`;
  301/302 rewrite `POST` to `GET` while keeping `PUT`/`DELETE` with body;
  303 rewrites to `GET`; 307/308 preserve method and body; `Authorization`
  is stripped across hosts/ports).
- Exceptions: `ClientError`, `ClientConnectionError`, `ClientOSError`,
  `ClientConnectorError`, `ClientConnectorDNSError`, `ClientSSLError`,
  `ServerConnectionError`, `ServerDisconnectedError`, `ClientPayloadError`,
  `InvalidURL`, `NonHttpUrlClientError`, `ClientResponseError`,
  `ContentTypeError`, `TooManyRedirects`, `WSServerHandshakeError`,
  `ServerTimeoutError`, `ConnectionTimeoutError`, and `SocketTimeoutError`.
  `asyncio.TimeoutError` and `StopAsyncIteration` also compile.

## Relative imports and TYPE_CHECKING

```python
from __future__ import annotations
from typing import TYPE_CHECKING
from android.view import View
from .letters import PREFIX, Letter, titles
from .WeatherCallback import WeatherCallback

if TYPE_CHECKING:
    from .MainActivity import MainActivity
```

A relative import names classes, functions, and constants of a file in the
same package. The file name can differ from the class name.

A file that has a function or a constant is a module. Its classes are
below the module name: `demo/letters/Letter`. The class of any other file
is directly in the package: `demo/Notice`. Thus the file of an activity
holds only its class. If not, the name `.MainActivity` in
`AndroidManifest.xml` does not match.

`TYPE_CHECKING` blocks hold imports only.

## Locals, casts, and conditions

```python
def requestLocation(self) -> None:
    permission = self.checkSelfPermission(
        "android.permission.ACCESS_COARSE_LOCATION"
    )
    if permission != PackageManager.PERMISSION_GRANTED:
        self.requestPermissions(
            ["android.permission.ACCESS_COARSE_LOCATION"],
            1,
        )
    else:
        self.watchLocation()
```

`==` and `!=` compare numbers and objects. `int` and `bool` use
`if_icmp`. Other numbers widen to one width that holds both, and then
compare. An `int` and a `float` compare as `double`. A `long` beside a
`float` or a `double` uses `py2apk.whole_order`, because a `double` cannot
hold each `long`.

Two references use `py2apk.same` when Java `equals` can give a wrong result:
for an `object`, for different number types, for `float` and `double` items,
and for dicts. It compares numbers by exact value, and containers item by
item. Other references use a null-safe `Object.equals`: a null left side is
equal only when the right side is null. Two `list[int]` or `list[str]` use
`Arrays.equals`.

Java gives `1` and `1.0` different hashes. So a lookup in a dict or a set
calls `py2apk.find_key` first when the key is an `object`, or a number of
another type than the keys. It returns the form that the container holds. An
insert does the same when the key type is `object`. All other lookups call
Java directly.

`<`, `<=`, `>`, and `>=` compare two numbers, two `str`, two sets, or two
sequences. A sequence is a list, a tuple, or `bytes`, and the first two items
that are not equal give the result:

```python
print([1, 2] < [1, 3], (1, "a") < (1, "b"), b"\x80" > b"\x7f", [] < [1])
```

`int` pairs use `if_icmp`. Two `str` use `py2apk.text_order`, which compares
code points, so an emoji comes after `"\uffff"`. Sets, sequences, and
`object` values use `py2apk.set_lt`, `set_le`, `set_gt`, or `set_ge`, and
these call `py2apk.order`. It returns 2 when there is no order, for NaN or
for two sets, and then all four operators are `False`. A list beside a tuple,
or a list beside a number, is a compile error. An `object` with no order
raises `TypeError`, and so does a list beside a tuple when both are `object`.
A class with an order method implements `py2apk.Ordered`, so `order` calls the
method with no reflection.

`x == 1` and `1 == x` both push the constant first. `name == "a"` and
`"a" == name` are both
`"a".equals(name)`. The constant is never null, so there is no test for null.
`x == None` is `x is None`.

`is` and `is not` test identity. Inside `if` and `while` they stay
jumps. Two objects use `if_acmpeq` and `if_acmpne`. `None` beside an
object uses `ifnull` and `ifnonnull`. A number beside `None` is never
the same value, so the test pops both operands. `is` between two
numbers is rejected. `while body is not None` branches and does not
keep the test. After `if not isinstance(x, str): return`, and inside
`if isinstance(x, str):`, the type of `x` is `str`. `missing = response is None` and `saved = body is None`
store a boolean: the same identity test, then `iconst_1` or `iconst_0`.

`and` and `or` combine tests. `and` does not evaluate the right test
when the left test is false. `or` does not evaluate the right test
when the left test is true. Inside `if` and `while`, a comparison stays
a jump. Stored `==`, `!=`, `and`, `or`, and `not` leave `0` or `1`.
`a == b == c` evaluates `b` once and skips `c` when `a == b` is false.
`not` of an `int` or `bool` is `ifne`. `not` of a `list[str]` is
`arraylength`.

```python
message = f"Hello, {name}" if name else "Hello, world"
```

```python
if (found := re.search("[0-9]+", text)) is not None:
    print(found.group())
while (left := left - 1) > 0:
    print(left)
```

`name := value` stores a local and leaves the value. It works in each
place that takes an expression. The name follows the rules of a normal
assignment: it keeps one type, and a `lambda` cannot capture it when it
gets a value again. In a `lambda`, the name is local to the `lambda`.

A conditional expression leaves one value. Both arms must be
compatible. Two numbers widen to the wider type. `if name` is the same
truth test as `if not name`.

```python
service = self.getSystemService(Context.LOCATION_SERVICE)
manager: LocationManager = service
```

The annotation inserts a `checkcast` when both sides are objects.

### Number conversions

```python
paint.setStrokeWidth(2)
location.setLatitude(24.7136)
ratio: float = 1
started: long = 0
```

A number widens without a cast when Java allows it: `int` to `long`,
`float`, or `double`; `long` to `float` or `double`; and `float` to
`double`. A Java `byte`, `short`, or `char` widens the same way. This
works for an argument, an annotated local, a later assignment, a field
of `self`, `return`, `yield`, a list item, `append`, a lambda result,
and the two arms of a conditional expression. `min` and `max` of two
different number types return the wider one.

The other direction loses data, so it needs a cast. A `double` argument
does not fit a `float` parameter. Write `float(x)` there, not
`double(x)`. `ty` cannot find this mistake, because it sees both types
as `float`. `py2apk compile` finds it, and the error lists the argument
types and the parameter lists that the Java class accepts.

A literal in a `double` or `long` place is stored with full precision.
A `float` variable keeps about 7 digits, also after it widens. Like
Java, `long` to `float` can lose digits.

When more than one overload fits, the compiler chooses like Java. It
looks at the class and all its bases. A match without boxing wins, and
then the most specific one: an `int` goes to `set(long)`, not to
`set(float)` or `set(Object)`.

## Strings

```python
message = "Hello, " + name
url = f"https://example.test/?lat={latitude}&n={count}"
label = f"{name}-{count:04d}-{latitude:.2f}"
padded = f"{count:04d}%"
text = str(count)
same = String.valueOf(count)
number = int(label)
width = float(label)
height = double(latitude)
size = len(label)
items = ["a", "b"]
count_items = len(items)
magnitude = abs(count)
smaller = min(count, 2)
larger = max(count, 2)
upper = label.upper()
lower = label.lower()
stripped = label.strip()
ended = label.endswith("z")
found = label.find("a")
changed = label.replace("a", "b")
parts = label.split(",")
joined = ",".join(parts)
```

No format spec uses `StringBuilder.append`, printing `True`, `False`, and
`None` for `bool` and `None`. F-string format specs support
`[[fill]align][sign][#][0][width][grouping][.precision][type]` with `<`, `>`,
`=`, `^`, signs `+`, `-`, ` `, `#`, `0`, literal and nested `int` width and
precision, `,`/`_` grouping, types `s`, `d`, `b`, `o`, `x`, `X`, `e`, `E`,
`f`, `F`, `g`, `G`, `%`, `c`, omitted type, and `!s`/`!r`/`!a` conversions
(`!s` and `!r` support scalars, `T | None`, floats, objects, lists, and
`bytes`; `!a` supports `str`, `int`, `bool`, and `None`).
Attribute, index, and call fields (`{user.name}`, `{items[0]:04d}`) compile
through expression lowering. Literal-template `str.format(...)`,
`str.format_map(m)`, and `format(x)` / `format(x, literal_spec)` lower to
f-strings with left-to-right argument evaluation. Constant-template `%`
formatting supports `%%`, `%(name)...` mappings (including `% {...}`),
flags `#`/`0`/`-`/` `/`+`, literal and `*` width and precision (including
`%.*d` and negative `%0*d`), C length modifiers (`%ld`, `%hd`,
`%Lf`), conversions `s`, `r`, `a`, `d`, `i`, `u`, `o`, `x`, `X`, `e`, `E`,
`f`, `F`, `g`, `G`, `c`, single operands, tuple literals, and known-arity
tuple variables. Formatting
uses `Locale.ROOT` and `py2apk`
helpers, counting Unicode code points for string width and precision (while
`len(str)` stays UTF-16 `String.length`). A literal `%` in a specced f-string
is emitted as `%%`. `split` takes no separator, a `str`, and `maxsplit`, as in Python, and the
result is a `String[]`. `join` takes any iterable of `str`, and
calls `py2apk.str_join`. `int("12")` is `Integer.parseInt`, and
`int("ff", 16)` reads another base.
`int` of a number is a cast, and the same split applies to `float` and
`double`. `len` of a `str` is `String.length`. `len` of a
`CharSequence` is `CharSequence.length`. An f-string appends a
`CharSequence` with `append(CharSequence)`. `len` of a string list is
`arraylength`. `if name` and `if not name` test a reference in Python's
order: null is false, then `__bool__` when the type has one, then the
same length `len()` uses. A length of 0 is false.

## Calls and static fields

```python
layout = LinearLayout(self)
layout.setOrientation(LinearLayout.VERTICAL)
layout.setGravity(Gravity.CENTER_VERTICAL)
request = Request.Builder().url(url).build()
client.newCall(request).enqueue(WeatherCallback(self))
```

Constructors, instance methods, static methods, and static fields are
the Java members `jars.db` already has. Chaining works when each call
returns an object. A field of a project class can be read from each
expression that has that type: `items[1].text`, `self.page.title`, and
`load().size`. The expression runs one time. A call may name parameters.
`Builder(title="Hello")` and `builder.setTitle(title="Hello")` pass
those values in JVM parameter order. Names come from the class file
for a `jars.db` method, and from the Python parameters for a project
function, method, or constructor. `setTitle(title="Hello")` and
`setTitle(titleId=1)` select different overloads.

## minSdkVersion checks

`py2apk compile` reads `sdkInfo.minSdkVersion` from `apktool.yml` and
rejects platform invokes, catalog static field reads (`getstatic`), and
platform class references whose API level is newer than that threshold.
The error names the dotted owner and member (or dotted class), the
required API level, and `minSdkVersion`, and points at the reference
line (including string annotations). Levels come from `api-versions.xml`
in the platform archive, stored as `api_levels` beside the cached
`android.jar`, with class introduction levels keyed under `API_CLASS_MEMBER` (`<class>`). A
member's own `since` wins over its class's `since`.

The check covers instance calls, static calls, imported static
functions, constructors, `super()` calls, catalog static field reads,
and class references in annotations, casts, class bases, exception
handlers, and nested-class names (checking only the outermost resolved
class). When both a class and an invoked member are newer than
`minSdkVersion`, type resolution runs first so the class error wins.
Project-local classes and entries absent from the table are never
rejected. A project with no `apktool.yml` is not checked. Editing
`minSdkVersion` recompiles sources even when their `.py` mtimes are
unchanged.

## Thread pool, callback, and Runnable

Java does take a function value when the parameter is an interface with
one method. This is that Java method, and the call site is a lambda:

```java
void executeTask(String taskName, Runnable onComplete) {
    onComplete.run();
}

executeTask("Data Sync", () -> System.out.println("Sync complete"));
```

`Runnable` is the parameter type. The lambda has no name of its own, so
the method Java calls is `run`. The Python below is the same call.
`lambda: ...` is `() -> ...`. A method such as `self.show_loaded` is
`this::showLoaded`, and it matches only when the arguments match `run`.

`Runnable` takes no arguments. Java calls it `run`.
`pool.execute` runs that function on a background thread.
`Handler.post` runs it on the thread that built the handler. Build it
from `Looper.getMainLooper()` and that thread is the UI thread.

Pass the method itself when its arguments match. `run` takes nothing
after `self`, so the first method below matches and `load_weather` does
not: `load_weather` still needs a `url`. The `lambda` is the function
written at the call.

```python
def show_loaded(self) -> None:
    self.status.setText("Loaded")

def load_weather(self, url: str) -> None:
    pass

self.pool.execute(self.show_loaded)
self.pool.execute(lambda: self.load_weather(self.url))
self.mainHandler.post(self.show_loaded)
```

`OnClickListener` is a function of the view that was clicked. Java
calls it `onClick`. `requestLocation` does not take that view, so the
lambda receives `view` and ignores it.

```python
refresh.setOnClickListener(lambda view: self.requestLocation())
```

`TextWatcher` declares three methods. `afterTextChanged` takes the
editable text. `beforeTextChanged` and `onTextChanged` take the text
and three ints. A lambda with one argument is `afterTextChanged`. The
other two methods are on the same synthetic class and return
immediately.

```python
name_input.addTextChangedListener(lambda text: self.updateGreeting(text))
```

`Callable` is a function that returns a value. Java calls it `call`.
It is the same shortcut when the expression type matches `call`.

A body with several statements is still a class. `FetchOnBackground`
is the background function. `ShowResult` is the UI function. One file
holds one class.

```python
from java.util.concurrent import Executors
from java.util.concurrent import ExecutorService
from android.os import Handler
from android.os import Looper

# Prefer async def for background work: its shared pool already has 4 ready
# threads. If you need a Java ExecutorService directly, share one pool for the
# whole app instead of creating one per Activity.

class AppPool:
    pool: ExecutorService = Executors.newFixedThreadPool(4)


class MainActivity(Activity):
    mainHandler: Handler

    def onCreate(self, state: Bundle) -> None:
        self.mainHandler = Handler(Looper.getMainLooper())
        AppPool.pool.execute(FetchOnBackground(self, url))
```

```python
from java.lang import Runnable

class FetchOnBackground(Runnable):
    activity: MainActivity
    url: str

    def __init__(self, activity: MainActivity, url: str) -> None:
        self.activity = activity
        self.url = url

    def run(self) -> None:
        self.activity.load(self.url)
        self.activity.mainHandler.post(ShowResult(self.activity))
```

```python
class ShowResult(Runnable):
    activity: MainActivity

    def __init__(self, activity: MainActivity) -> None:
        self.activity = activity

    def run(self) -> None:
        self.activity.status.setText("Loaded")
```

OkHttp `Callback` is two functions, not one. Java calls the success
function `onResponse` and the failure function `onFailure`. Exactly one
of them runs, later, on a background thread. A `lambda` stands for one
function, so it cannot stand for both. This is not a `with` block: the
block would run now, and the network finishes later. The reason is in
[ROADMAP.md](../ROADMAP.md). The class below is the form that compiles.

```python
class WeatherCallback(Callback):
    activity: MainActivity

    def __init__(self, activity: MainActivity) -> None:
        self.activity = activity

    def onFailure(self, call: Call, error: IOException) -> None:
        self.activity.showStatus("Weather request failed")

    def onResponse(self, call: Call, response: Response) -> None:
        body = response.body()
        if body is None:
            self.activity.showStatus("Weather response had no body")
            return
        self.activity.showStatus(f"Temperature: {body.string()}")
```

## Promise and daemon executor runtime

`from py2apk import Promise, rejected, resolved, submit` gives the async
runtime helpers. A `Promise` holds a result or a `Throwable`. `complete`
and `fail` settle it once; a later settlement call is a no-op. They store
the value or error before setting the published `AtomicBoolean` and
releasing the semaphore. `fail(None)` raises `NullPointerException`
instead of resolving to `None`. `get` blocks with
`Semaphore.acquireUninterruptibly()`, keeps an interrupt status, then
returns the result or rethrows the stored throwable. `is_done` reads the
published `AtomicBoolean`, so it stays correct while waiters acquire and
release the semaphore. `resolved(value)` and `rejected(error)` return
already-settled promises.

`submit(task: Runnable)` and `Promise.schedule(task: Runnable)` schedule
work on one shared daemon thread pool. A project class or module with an
`async def` warms the pool in `<clinit>` without blocking: 4 ready daemon
threads start in the background, the pool grows to a hard ceiling of 16
during a burst, and extra tasks wait in an unbounded queue. Idle threads
above 4 exit after 60 s and the pool never shrinks below 4. Programs
without `async def` start no pool threads.

`Promise.get()` in a normal `def` keeps its pool thread. While it waits, the
thread runs the tasks that the result depends on. When every pool thread
waits in `get()`, it also runs other tasks of the queue. So `get()` works
even at a ceiling of 1. Blocking on the Android UI thread (`asyncio.run`,
`Promise.get` on an unfinished `Promise`, or `await` on an unfinished
Java `Future`) raises `RuntimeError`; start an `async def` from the UI
thread without waiting and update views with `runOnUiThread`. Calling
`asyncio.run` from a pool thread raises `RuntimeError`. An unhandled
error in an unawaited `async def` or `create_task` statement prints its
traceback to `stderr` (logcat on Android); a failed `Promise` kept in a
variable and never awaited reports its error when garbage-collected.

Java method parameters of type `Object` accept primitive arguments. The
compiler boxes them with the wrapper `valueOf` call, so calls such as
`promise.complete(1)` and `resolved(True)` work from Python source. The
runtime also ships the `AsyncIterator.j` and `AsyncIterable.j` interface
classes for the async lowering goals.

## async def and await

An `async def` module function or class method compiles to a suspending
state-machine `Promise` subclass and an `$enter` entry method. The public
wrapper schedules the task on the shared pool (4 ready daemon threads,
ceiling 16) and returns the `Promise`. `await m(...)` calls `m$enter` for a
known `async def` (including inherited methods and `super().m()`), running
the first piece inline on the caller's thread with no queue when it does not
pause; if it pauses, the caller registers itself with `Promise.then` and
releases its thread. An `await` of a module function of the same file that
has no pause of its own is a plain call, with no task object. A cycle of
functions that call each other keeps the task object.
`asyncio.run(...)` always runs on a pool thread.
`async for` over an async generator uses `$anext_enter` and `$aclose_enter`
and never blocks a pool thread. A `super().method(...)` call in a synthetic
task or generator body goes through a bridge on the owner class, so
`invokespecial` runs from the right class. Awaiting inside a `with` on a
`java.util.concurrent.locks.Lock` is a compile error that points to
`asyncio.Lock`.

```python
from py2apk import Promise

async def double(value: int) -> int:
    return value * 2

class Calculator:
    base: int

    def __init__(self, base: int) -> None:
        self.base = base

    async def add(self, promise: Promise[int]) -> int:
        value = await promise
        self.base = self.base + value
        return self.base
```

`await` accepts a `py2apk.Promise` with known element metadata or a
Java `java.util.concurrent.Future` subtype. A wait for a `Promise` releases
the thread. A wait for a `Future` blocks it, because an API 21 `Future` has
no callback. The awaited result is unboxed or
cast back to its element type; a primitive restores through a boxed
`checkcast` then `xxxValue`. `Promise[None]` is awaited in statement or
void-return position and cannot be stored as a value. A `Promise[T]`
local or parameter records `T`; assigning a promise with a different
known element type is rejected. `resolved(value)` infers its element
from the argument type, and `rejected(error)` is accepted in statement,
`try`, annotated, or cast contexts. Awaiting a raw or unknown `Promise`
or a `Callable` value is rejected.

`await` works inside expressions, calls, `if`, `while`, `for`, `with`,
`try`/`except`/`finally`, comprehensions, and the first iterable of a
generator expression. The order is the order of CPython: a value to the
left of an `await` is read before the wait, also in `x += await f()`,
`self.items.append(await f())`, and an f-string. The exception is
the original throwable of the task. `Future.get()` instead
wraps task failures in `ExecutionException`, with the original failure
as its cause. A `Future` result is `Object` unless an annotated
assignment, `return`, call argument, or `typing.cast(...)` narrows it.

`async def __init__`, decorated `async def`,
missing annotations, and storing a `None` await are rejected with
source locations. Awaited `Callable` values stay out of scope.

### async with

`async with` compiles only inside an `async def`. Each item awaits
`__aenter__` before its target is bound, and awaits `__aexit__` once on
every way out: the end of the block, an error, `return`, `break`, and
`continue`. The target binding stays inside the protected range, so a
failed tuple unpack still calls `__aexit__` with the error. `__aexit__`
may return `None`, `bool`, `bool | None`, or `object`; a truthy result
suppresses the error. `__aenter__` and `__aexit__` must be `async def`
methods, and `__aexit__` takes the three exception arguments. Multiple
items nest from left to right. The lowering is a `try`/`except`/`finally`
form, so `async with` also works with `yield` in an async generator.
`contextlib.aclosing` works with `async with`. `asynccontextmanager` remains
rejected.

### asyncio

`asyncio` runs suspending tasks on the shared pool (4 to 16 threads) with
no event loop, plus a dedicated I/O pool (4 to 64 threads) for blocking
calls (`to_thread`, reads of streams, and `aiohttp._exchange`) and one timer
thread for `sleep`, `wait_for`, and `timeout`. Connect and write have a small
pool of their own (1 to 16 threads), and so does closing a socket (1 to 4).
Both start on their first use. So 64 reads that wait cannot stop the write
that ends them, and a slow close cannot stop the timer. A call to an
`async def` starts at once, so `create_task(load())` is the same as `load()`.

- Synchronization: `Lock`, `Semaphore`, `BoundedSemaphore`, `Event`,
  `Condition`, and `Queue` (`maxsize`, `put`, `get`, `put_nowait`,
  `get_nowait`, `join`, `task_done`, `QueueEmpty`, `QueueFull`) keep fair
  waiter lists and block no pool thread. A cancelled wait loses no permit
  and no item.
- Tasks and cancellation: `asyncio.Task[T]` (alias of `Promise[T]`)
  provides `cancel()`, `cancelled()`, `done()`, `result()`, `exception()`,
  and `add_done_callback(f)`. `CancelledError`, `InvalidStateError`,
  `shield`, `wait_for(task, timeout=...)`, `async with timeout(delay)` (with
  `expired()`), `TaskGroup`, and builtin `ExceptionGroup` (`message`,
  `exceptions`) are supported. A cancel goes to the innermost wait, also in
  an async generator, so a task can catch it and go on. `wait_for` and
  `TaskGroup` wait until the cancelled tasks end.
- Blocking offload and streams: `asyncio.to_thread(f, *args)` evaluates the
  arguments at the call, and runs `f(*args)` on the I/O pool.
  `open_connection`, `StreamReader` (`read`, `readline`, `readexactly`,
  `readuntil`, `IncompleteReadError`, `LimitOverrunError` after 64 KiB), and
  `StreamWriter` (`write`, `drain`, `close`, `is_closing`, `wait_closed`)
  close the socket on cancel. `contextlib.nullcontext` and
  `contextlib.aclosing` also work with `async with`.

```python
import asyncio
import ssl


async def fetch(host: str) -> bytes:
    context = ssl.create_default_context()
    reader, writer = await asyncio.open_connection(host, 443, ssl=context)
    try:
        writer.write(f"GET / HTTP/1.0\r\nHost: {host}\r\n\r\n".encode())
        await writer.drain()
        return await reader.read(-1)
    finally:
        writer.close()
        await writer.wait_closed()


async def sizes(hosts: list[str]) -> list[int]:
    pages = await asyncio.gather(*(fetch(host) for host in hosts))
    return [len(page) for page in pages]
```

`gather` gives a list. It keeps the order and the types, also for two results
with different types. `asyncio.run(main())` waits for the result in a function that is not
`async`. Do not call it on the UI thread. TLS checks the certificate and the
host name, and it needs Android 7.0 (API 24). The `weather_aiohttp` and
`github_top` templates are full examples.

### Async generators, async for, and anext

An `async def` with `yield` is an async generator. Its public method
returns a synthetic `Class$agen$N` object synchronously. That class
implements `py2apk/AsyncIterator`, `py2apk/AsyncIterable`, and
`java/lang/Runnable`. `__aiter__` returns the object. `__anext__`
creates a `py2apk.Promise`, acquires an `AtomicBoolean` running guard,
and submits one state-machine step to the shared daemon executor. A
concurrent `__anext__` call fails its promise with
`java.lang.IllegalStateException` and the message `asynchronous
generator is already running`. The step method is private and throws
`java.util.NoSuchElementException` when exhausted. An uncaught exception
in the generator sets `$state = -1` before failing the promise, so a
later `__anext__` throws `java.util.NoSuchElementException` instead of
running the body again. The guard clears before settlement, and yielded
primitives are boxed for the promise.

Return annotations `-> T`, `-> AsyncIterator[T]`, and
`-> AsyncIterable[T]` set the yielded element type. `-> None` with a
yield, `yield from`, a return value, a wrong yielded type, yield in a
lambda, and raw or malformed `AsyncIterator`/`AsyncIterable`
annotations are rejected. `collections.abc.AsyncIterator[T]` and
`AsyncIterable[T]` map to the runtime interfaces and record `T` on
parameters and locals.

`async for` is allowed only inside an async definition. It awaits each
`__anext__` result and releases its thread while it waits, catches
`java.util.NoSuchElementException` for exhaustion, and supports `break`,
`continue`, and `else` like a synchronous `for`. It accepts synthetic
async generators, user classes that define `__aiter__` and an `async
def __anext__`, separate user iterable and iterator classes, iterator-only
classes, and values typed with `AsyncIterator[T]` or
`AsyncIterable[T]`. A user class gets the async interfaces it needs, an
implicit `__aiter__` returning `this` when it only defines
`__anext__`, and a concrete-return `__aiter__` bridge when needed.
Annotated `async for` targets support a name or a tuple unpack.

`anext(it)` and `anext(it, default)` return the iterator's typed
`Promise`, so `await anext(...)` and `p = anext(...); await p` restore
`T`. The default value resolves when `__anext__` fails with
`NoSuchElementException`. `anext` works inside and outside async
definitions and calls `__anext__` directly without calling `__aiter__`
on each step. Keyword arguments, `AsyncIterable[T]` annotations, and
non-async iterators are rejected. `async for` over arrays, lists,
strings, synchronous generators, or objects without a usable async
iterator is rejected. `asynccontextmanager` remains rejected.

## Function values

A module function or a `lambda` can be stored, passed, returned, and
called later. The value is an object whose method is `call`. Import
`Callable` from `typing` or `collections.abc`. A `lambda` with
parameters needs that annotation. A zero-argument `lambda` does not.
The captured names must not be assigned again.

```python
from typing import Callable

def square(n: int) -> int:
    return n * n

def apply(fn: Callable[[int], int], value: int) -> int:
    return fn(value)

def use(n: int) -> int:
    added: Callable[[int], int] = lambda x: x + n
    direct = lambda: n + 1
    return apply(added, 1) + apply(square, 2) + direct()
```

`direct` is `Callable[[], int]`. `added` closes over `n`. `square` is
passed as a value and called inside `apply`. `Thread(target=fn)` stays
rejected.

A class can keep a function in a field and call it as `self.on_text(text)`.
A method of `self` is also a function value for a `Callable` parameter:

```python
class Notice:
    on_text: Callable[[str], None]

    def __init__(self, on_text: Callable[[str], None]) -> None:
        self.on_text = on_text

    def send(self, text: str) -> None:
        self.on_text(text)

class Screen:
    def show(self, text: str) -> None:
        print(text)

    def run(self) -> None:
        Notice(self.show).send("hello")
```

## map, filter, and sorted

`map(fn, xs, ...)`, `filter(fn, xs)`, and `sorted(xs)` take one or more
arrays or `ArrayList` values and eagerly return a new `ArrayList`. `sorted`
also accepts a `set`, a `dict` (sorting its keys), `d.keys()`, `d.values()`,
and `d.items()` as `(key, value)` tuples.
`map` accepts two or more sequences (with a module function or a
`lambda`), stopping at the shortest sequence. `filter(None, xs)` keeps
truthy items. For single-sequence `map` and `filter`, `fn` is a
one-argument `Callable`, a module function, or a `lambda` whose
parameter type comes from the sequence. `sorted` also takes `key` and
`reverse`. `reverse` may be any `bool`. A builtin works in place of
`fn`: `map(str, xs)`, `sorted(words, key=len)`, and `key=str.lower`.

The items, and the results of `key`, are numbers, `str`, `bool`, lists,
tuples, `bytes`, sets, or `object` values: `sorted(d.items())` and
`sorted(words, key=lambda w: (-len(w), w))`. An object of a class with
`__lt__` works too. `list.sort`, `min`, and `max`
use the same order. `min` and `max` accept `default=` for an empty sequence.
A plain ascending sort of `int`, `long`, or `bool` calls
`Collections.sort(List)`. The other plain sorts call `py2apk.sort_items`.
With `key` or `reverse`, the compiler builds `Owner$cmp$N`, which implements
`Comparator`, and swaps the two `compare` arguments when `reverse` is true.
`py2apk.sort_order` gives each pair an order, because Java can stop with an
error when it is not consistent.

Pass 2 also lowers mixed `print(a, *items, b)` calls, chained
comparisons with `in` or `not in` (such as `1 < x in items`),
`dict((k, v) for ...)`, `xs.extend(x for ...)`, `iter(x)` /
`iter(callable, sentinel)`, and non-constant chained assignments
(`a = b = [1]`). `from math import pi, e, tau, inf, nan, isinf, isnan,
isfinite` binds those constants and predicates (minSdk 21 safe) and respects
local shadowing.

Additional supported forms:

- Non-finite floats (`math.inf`, `math.nan`, `1e400`), Python float text
  formatting (`float_text`), CPython-compatible `float()`/`double()` string
  parsing, `int(nan)` (`ValueError`) and `int(inf)` (`OverflowError`), and
  float `%`/`//` on non-finite operands.
- `print()` evaluates positional arguments and keywords (`sep`, `end`,
  `flush`, `file=None`) in CPython source order before writing output.
- `next(it)` and `next(it, default)` (with eager default evaluation and
  PEP 479 `RuntimeError` when `StopIteration` escapes a generator body).
- `LookupError` catches both `KeyError` and `IndexError` (`except`,
  `contextlib.suppress`, `isinstance`); `KeyError` formats 0/1/multi-arg
  messages and `repr(e)` matches Python exception names.
- Set subset/superset comparisons (`<=`, `<`, `>=`, `>`) on typed sets,
  `dict.keys()`/`dict.items()` views, inline `set()`, and chained/untyped
  comparisons.
- Chained mutable container assignments (`a = b = [1]`, `[]`, `{}`, `set()`,
  `self.p = self.q = [1]`) and Pass-1 fixed-point `$grown[T]` promotion for
  mutating `list[T]` parameters (keeping read-only `list[T]` and `main(args)`
  as zero-overhead `[T` arrays).
- Runtime dynamic and composed format specs (`format(x, spec)`,
  `f"{x:{spec}}"`, `"{:{}}".format(...)`, `z`, `n` in C locale), runtime
  non-literal templates (`tmpl.format(...)`, `tmpl.format_map(m)`,
  `tmpl % x`), `*args`/`**kwargs` in `str.format`, and `bytes %` (including
  `b"%b"`) via `py2apk` helpers.
- First-class `slice` objects (`s = slice(...)`, `xs[s]`, `xs[s] = rhs`,
  `del xs[s]`, `s.indices(n)`), optional `int | None` slice bounds, and
  multi-index tuple subscripts (`a[1, 2]`).
- `@dataclass(eq=..., init=..., repr=...)`, `@<name>.deleter` with
  `del obj.prop`, `asyncio.Queue[T]`, `gzip.compress(data, compresslevel, mtime)`,
  cross-module mutable globals (`other.x += 1` and `from other import x`),
  `Callable[..., R]`, `lambda *args`/`**kwargs`, keyword calls on locally
  bound function values, alias-safe `a = {}; a |= {...}`, and custom
  `__or__`/`__ior__` on user classes.

```python
def square(n: int) -> int:
    return n * n

def use(xs: list[int], words: list[str], flag: bool) -> int:
    total = 0
    for item in map(square, xs):
        total = total + item
    for item in filter(lambda x: x > 0, xs):
        total = total + item
    for word in sorted(words, key=lambda s: len(s), reverse=flag):
        total = total + len(word)
    return total
```
