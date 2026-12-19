# Python that does not compile

The snippets below are rejected. The Java call, or the named class in
[Python that compiles](covered.md), is what to write instead. Longer
reasons for aliases and listeners are also in [ROADMAP.md](../ROADMAP.md).

## Lambda

A `lambda` passed to an interface still has to match one method by
argument count. `enqueue` takes `Callback`. `onResponse` and
`onFailure` both take two arguments, so this stays a named class:

```python
call.enqueue(lambda: self.showStatus("ok"))
```

An unannotated `lambda` with parameters has no types to store:

```python
clicked = lambda view: self.requestLocation()
```

`Callable[..., R]`, a keyword call of a function value, a general
decorator, `*args`, and a capture of a local that is assigned again
stay rejected. A zero-argument `lambda`, an annotated `Callable`, and
a module function used as a value do compile. See
[Python that compiles](covered.md).

## Statements the subset rejects

`try`, `raise`, and `with` compile, including an `except` tuple.
`for` compiles for an array, an `ArrayList`, a slice of either, a
generator, `range`, and `enumerate`. `break`, `continue`, and
`for`/`else` compile.
A tuple of names in `for` compiles on an array. Starred targets,
nested tuples, `[a, b]`, and a scalar iterable stay rejected. `while`
compiles, and so does `while else`, `+`, `-`, `*`, `/`, `//`, and `%`
on `int` and `float`, a
same-length unpack, an ordered comparison such as `<`, and a valued
`return`. A starred target does not.

`yield from`, a `yield` that receives a sent value, and `yield` inside
a `lambda` are rejected. A `yield` whose value is not the method's
element type is rejected.

Module-level constant assignments accept only annotated `int`, `bool`,
`float`, `str`, and `bytes` literals. Unannotated module assignments,
non-literal initializers, duplicate constant names, constant
reassignment, and cross-module constant re-exports stay rejected.

Default parameter values on project functions, methods, and
constructors accept only trailing `int`, `float`, `bool`, and `str`
literals (including unary `-` on numbers). Non-literal defaults, names,
calls, expressions, mutable or container defaults, `bytes`, `None`
without `| None` in the type,
`double`/`long`/class/array/generic defaults, defaults on `self`,
keyword-only parameters, positional-only parameters, `*args`,
`**kwargs`, and default filling on Java catalog methods or lambdas stay
rejected.

## Expressions the subset rejects

```python
def scale(latitude: double) -> None:
    half = latitude / 2
mixed = [1, "a"]
pairs = {"a": 1, "b": "c"}
flags = {True}
point = (1, 2)
buf = bytearray(b"hi")
```

`+` concatenates `str`. `+`, `-`, `*`, `/`, `//`, and `%` work when
both sides are `int` or `float`. `double`, `bool`, and unary minus on
`float` do not, so `latitude / 2` is rejected when `latitude` is
`double`. An index compiles, including `items[0]`. A slice expression
copies. Slice assignment, `slice()`, and a comma slice stay rejected.
`name := value` compiles, but a name that only a comprehension stores
is not known after the comprehension. `item.text = value` is rejected:
only a field of `self` takes a new value.
`and` and `or`
store `0` or `1`, and so do `==`, `!=`, and `not`. An ordered compare
still accepts only `int` and `bool`. `in` inside a chained comparison is
rejected. A generator expression compiles only in `join`, `sorted`, and
`list`, and an `async` comprehension does not compile. A list or a
dict needs one element type. `[1, "a"]` and `{"a": 1, "b": "c"}` are
rejected. `[1, 2.5]` is rejected too: the numbers in a literal do not
widen, so write `[1.0, 2.5]`. After erasure an `ArrayList`, a `LinkedHashMap`, or a
`HashSet` has one element type, and this compiler does not invent a
common superclass
such as `Object` for the mix, nor a Java 17 `sealed interface` /
`record` tagged union (like a recursive `JsonValue` ADT). Py2APK emits
Jasmin bytecode without Java 16/17 `Record` or `PermittedSubclasses`
attributes, `java.lang.Record` requires Android API 34+, and wrapping
elements in union records would break direct Java collection interop.
An empty `[]` or `{}` has no type to
choose. A tuple value is rejected. `bytes` (`b"..."`) compiles to `byte[]` (`[B`) and supports `.decode("utf-8")` with `errors="strict"` or `errors="replace"`, but other encodings, other `errors` modes, other `bytes` methods, item assignment (`b[0] = 1`), `for` iteration, `==`/`!=`, `+`, and `bytearray` stay rejected. A set literal
compiles to `HashSet`. Still rejected: `for x in s`, `add`,
`remove`, `set()`, `frozenset`, an empty set, and `set[T]`. A set
does not promise iteration order, and a non-hashable element is not
diagnosed. `a, b = b, a`
is an assignment, not a tuple value.

```python
text = f"{count:n}"
text = f"{rate:z.2f}"
text = f"{rate!r}"
text = "{0:04d}".format(count)
text = "%(name)s" % mapping
text = "%*d" % (4, count)
text = tmpl % count
```

`str.format`, the `format()` builtin, `z` and `n` format options, nested
fields outside width and precision, `%(name)s` mapping formatting, `*` width
or precision, dynamic `%` templates, `%b`, formatting `bytes`, and `!r`/`!a`
(or `%r`/`%a`) for floats, bytes, objects, arrays, or tuples are rejected.
No-spec `float`/`double` text keeps Java `StringBuilder.append` output, and
`!s` and `%s` on `float`/`double` keep Java `String.valueOf` text (`1.0E7`,
not `10000000.0`).

A literal width or precision above 1000000 is rejected at compile time. A
nested width or precision above 1000000 raises `IllegalArgumentException` at
run time. Python has no such limit.

An omitted-type float spec, such as `f"{rate:20}"`, uses the Python `repr`
layout. The digits come from `Double.toString`. A `float` value first widens
through `Float.toString`, so `0.1` prints as `0.1`. These digits are the
shortest on JDK 19 and newer. An older runtime, such as some Android
versions, can print more digits for some values. For a subnormal value, Java
prints at least two digits (`4.9e-324`, not `5e-324`).

Float types `e`, `f`, `g`, `%`, and the omitted type with a precision round
the exact binary value half to even through `BigDecimal`, as CPython does
(`f"{2.5:.0f}"` is `2`, `f"{1e22:.1f}"` prints every digit). A `float` value
widens through its shortest decimal text first, so `f"{x:.20f}"` on `0.1`
prints the digits of the `double` `0.1`, not of the 32-bit value.

`!r`, `!a`, `%r`, and `%a` escape the characters that Python's
`str.isprintable` rejects. The check uses `Character.getType`. For a code
point that one Unicode version assigns and the other does not, the escape
can differ from CPython.

## Calls and types that are not aliases

```python
print(message, sep=" ")
rest = map(str, items)
paired = map(square, items, other)
total = sum(items)
handle = open("notes.txt")
name = json.loads(text)
```

These names are not rewritten. A Python object protocol would be
required, and the Java method does not have the same shape. Keyword
arguments work when the callee has parameter names. `**kwargs` is
rejected. So is a repeated keyword, a keyword that overlaps a
positional argument, a keyword that names no parameter, and a keyword
call whose overload has no names. `append` and `suppress` still take
positional arguments only.

* `repr`, `reversed`, `zip`
* `any`, `all`, `sum`, `open`, `round`
* `dict`, `set`, `tuple`, and `list` without one argument
* `json.loads` outside `Cls(**json.loads(text))`, `pickle`, `pathlib`, `os`, `hashlib`
* `threading`, `asyncio`, `sqlite3`, `subprocess`
* `copy`, `enum`, `dataclasses`, `random`, `heapq`, `collections.deque`

A literal `split` quotes a non-empty separator and calls `String.split`
with limit `-1`. `join` calls `py2apk.str_join`. No-arg `split`,
`split(None)`, an empty separator, `maxsplit`, keywords, a non-literal
regex `split`, empty literals, and a non-`str` sequence stay out.
`base64` is not lowered yet.

`map`, `filter`, and `sorted` compile for one array or `ArrayList`.
`map(fn, xs, ys)`, `map(str, xs)`, `filter(None, xs)`, and `sorted` of
`bool` or an object without `key` stay rejected. `key` runs on every
comparison, so a sort calls it `O(n log n)` times rather than once per
element. `Float.compare` and `Double.compare` use Java's total order:
`NaN` is greater than every number, and `-0.0` is less than `0.0`.

`socket` and `urllib` are not copied from CPython. Their target is
`java.net` (`java.net.URL`, `java.net.HttpURLConnection`, `java.net.Socket`,
and `java.net.InetAddress`). `socket` ships `AF_INET`, `AF_INET6`,
`SOCK_STREAM`, `SOCK_DGRAM`, `inet_aton`, `inet_ntoa`, `gaierror`, and
TCP client `socket` (`with`, `connect`, `send`, `recv(size)`, `close`,
`settimeout(seconds: int)`). `recv` flags, `settimeout` `float`/`None`/
non-blocking `0`, `bind`, `listen`, `accept`, UDP, `makefile`, and
`ssl` stay out of scope.
`urllib.request.urlopen` is the shipped GET slice (with `timeout=` in
milliseconds, `0` for no timeout); `Request`, POST (`data=`), auth,
cookies, handlers, `URLError`, `HTTPError`, `read(n)`, two-argument
`headers.get`, `http.client`, and `ssl` stay out of scope. OkHttp in
the `weather_okhttp_gson` template is a dependency
the project imported, not that lowering. kotlin-stdlib is only for an
API `java.net` cannot express cleanly. `aiohttp` is the example, and
it is not a builtin.

`re` compiles, and [Python that compiles](covered.md) lists what it has.
These parts of `re` do not compile:

- `span`, `groups`, `subn`, and `findall` with more than one group, because
  they need a tuple. `findall` raises `re.error`. Use `finditer`.
- `lastindex` and `lastgroup`, because Java does not tell which group closed
  last. `template` and `purge`.
- `group("name")`, `group(1, 2)`, and `found[1]`. Use `group_name("name")`.
- A function as the replacement, `bytes`, and a compiled `Pattern` as the first
  argument of a module function. Call the method of the `Pattern`.

These patterns raise `re.error`, but CPython accepts them:

- Inline flags `(?i)` and `(?i:...)`, and the condition `(?(1)a|b)`.
- `LOCALE` and `DEBUG`.
- A group name with a letter that is not ASCII.
- `&&` and `[:alpha:]` in a set. Java can read them as set operations.

These results can differ from CPython:

- `ASCII` with `UNICODE` raises `re.error`, not `ValueError`.
- An unknown group in `group`, or an unknown name, raises `re.error`, not
  `IndexError`.
- After an empty match, Java continues at the next character. CPython first
  looks for a longer match at the same place. `re.findall("|a", "a")` is
  `["", ""]` here and `["", "a", ""]` in CPython.
- `re.finditer` reads the pattern at the first item, not at the call.
- Offsets count UTF-16 units, as `len` does.
- A lookbehind with a limited length that is not fixed compiles.
- Android uses the regular expressions of ICU. It ignores the ASCII limit of
  `I` with `A`. The tests run on the JVM, not on a device.

## Async syntax and runtime

`async def`, `await`, async generators, `async for`, and `anext()`
compile for the typed subset. User classes with `__aiter__`, an `async
def __anext__`, or separate iterable and iterator classes work in
`async for`, and `AsyncIterator[T]`/`AsyncIterable[T]` annotations carry
the element type. `anext(it)` and `anext(it, default)` work in and
outside async definitions; `anext` calls `__anext__` directly and does
not call `__aiter__` on each step. `async with`, `asynccontextmanager`,
and `aclosing` stay rejected. There is no event loop or `asyncio`
scheduler. Awaiting a raw or unknown `Promise`, awaiting a plain
`Callable` value, `async def __init__`, decorated async definitions,
nested async definitions, `yield from` in an async generator, `-> None`
with `yield`, and a return value from an async generator stay rejected.
`anext()` rejects keyword arguments, non-async iterators, and
`AsyncIterable[T]` annotations. `async for` rejects arrays, lists,
strings, synchronous generators, objects without a usable async
iterator, and raw or malformed async iterator annotations. Concurrent
`__anext__` calls fail one promise with `IllegalStateException` instead
of racing the state machine. `Future.get()` wraps failures in
`ExecutionException`; `Promise.get()` rethrows the original throwable.
`Promise.get()` ignores interrupts through
`Semaphore.acquireUninterruptibly()`, keeps the interrupt status, and
continues. The shared executor is an unbounded cached daemon thread
pool with no configuration or cap; a very large fan-out of blocking
async tasks can create many native threads. There is no timeout or
cancellation argument on `await`.

## Class shape

```python
class Outer:
    class Inner:
        pass

class ApiService:
    @GET("users/{id}")
    def getUser(self, userId: str) -> Call:
        pass

@dataclasses.dataclass(frozen=True)
class User:
    name: str
```

A decorator other than `@contextmanager` or basic `@dataclass` (no
arguments, no `field()`, `frozen`, `order`, `__eq__`/`__repr__`
synthesis, `__post_init__`, or inheritance), a nested class, and a
second base are rejected. Several classes in one file compile.
The compiler emits `.class` and `.implements` from class syntax, not
`.interface`, except small runtime interfaces emitted by an intrinsic.
It does not emit runtime-visible annotations or a generic `Signature`.
Retrofit's `ApiService` needs those, so declaring it does not compile.
Implementing `Callback` in a named class does.

Fields outside `@dataclass` cannot be initialized where they are
declared, and `private` and `final` are not emitted.

## API levels not checked

The `minSdkVersion` check covers invokes, catalog static field reads
(`getstatic`), and platform class references. It does not cover:

- Catalog instance field reads (`getfield` is not emitted for catalog
  fields).
- Extension SDK levels (`<sdk id=... shortname=...-ext>`).
- `deprecated` and `removed` diagnostics.
- A separate `compileSdkVersion`.
- `py2apk check` and `ty` integration.

## Pure Python modules

`bisect`, `itertools`, `fnmatch`, `html.escape`, `urllib.parse`,
`textwrap`, `shlex`, `colorsys`, `calendar`, `fractions`, `gzip`, `re`, and
`contextlib` compile from `Py2APK/stdlib`. `gzip.open`, `gzip.GzipFile`,
and optional `compresslevel` / `mtime` arguments on `gzip.compress` stay
rejected. Lazy or function-scoped imports are not supported: an `import`
or `from ... import` inside a function or method binds statically for
the whole module at compile time (not when the line or branch runs), and
if two functions bind the same local alias to different targets, the
later binding wins. A project file of the same
name wins. The host `.py` is used only when neither of those exists.
`*args` does not compile, so those modules are the subset that
does. `json.dumps` and dataclass `from_json` are lowered via
`org.json.JSONObject`, while lists and nested dataclasses stay rejected. `heapq`, `difflib`, `argparse`, and
`pprint` are not bundled. `aiohttp` is not bundled.

`contextlib` covers `@contextmanager`, `closing`, `nullcontext`, and
`suppress`. These stay rejected:

- `@dec()`, more than one decorator, and a decorator on a class.
- Two yields, or a yield inside a loop, under `@contextmanager`.
- `suppress` given a value that is not a type name, and `ExceptionGroup`.
- `closing` on a value that is not `AutoCloseable`.
- `ExitStack`, `chdir`, `redirect_stdout`, `redirect_stderr`,
  `asynccontextmanager`, and `aclosing`.
