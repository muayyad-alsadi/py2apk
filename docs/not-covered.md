# Python that does not compile

The compiler reads Python and finds the types. It stops with the file, the
line, and the reason when a type is not clear, or when a form is not
supported. [Python that compiles](covered.md) shows what works.

## requests

These fail with no error message. Read them first:

- `stream=True` and `iter_content`. The full body is in memory.

These are not in the module:

- `verify=`, `cert=`, `hooks`, adapters, `PreparedRequest`, proxy
  authentication, and a `(connect, read)` timeout.
- `deflate` and `br`. The body stays packed.
- `elapsed`, `apparent_encoding`, `links`, and `Response.request`.
- The exact text of CPython errors, and a Python traceback object.
- HTTP methods that the platform does not know (`PATCH` works on Android,
  not on OpenJDK).
- A second base class. `ConnectTimeout` is a `Timeout`, and it is not
  also a `ConnectionError`. `JSONDecodeError` is a `ValueError`, and it is
  not also a `RequestException`.

## aiohttp

- One base class per exception: `ServerTimeoutError` extends `TimeoutError`
  so `except TimeoutError` catches it, and `except aiohttp.ClientError`
  does not. `InvalidURL` extends `ClientError` and is not a `ValueError`.
- The full response body is read before `__aenter__` returns. `resp.content`
  (`read`, `readline`, `iter_chunked`, `iter_any`) reads from memory, not
  streamed network chunks.
- One blocked read can go past `ClientTimeout.total` by at most the time
  left when that read started.
- A cancel of a request that waits for an I/O thread sends nothing. A cancel
  that comes later closes the connection, but the server can already have the
  request.
- Not supported: `ws_connect`,
  `TCPConnector(limit=...)`, module-level `get`/`post` (not in CPython
  either), HTTP servers, `ssl=False`, `GET` with a body, proxy
  authentication, `yarl.URL` (`resp.url` is `str`), `RequestInfo`,
  `TraceConfig`, and Python traceback objects.

## Results that differ from CPython

These forms compile, but the result is not the same. Read this list first.

- An `int` has 32 bits. `n * n` and `2 ** n` with `int` names wrap around, and
  give no error. Use a place of type `long`, as in `area: long = n * n`, or
  compile with `--checked-int` to get an `OverflowError`. A literal `2 ** 40`
  is a `long`.
- `--checked-int` does not check arithmetic on an `object`, `sum`, `abs`, and
  `//`. An `&` with a mask literal of 32 bits or more, and the arithmetic
  below it, wraps around in 64 bits, because hash functions need that.
- `OverflowError` and `ZeroDivisionError` are both `ArithmeticException` in
  Java. So `except ZeroDivisionError` also catches an overflow.
- An untyped `int` result of more than 64 bits wraps around too.
- `n in [n]` is `False` when `n` is NaN. CPython finds the same object.
- A lookup of `-0.0` does not find `0.0` in a `set[float]` or in a dict with
  `float` keys, and `{0.0, -0.0}` has two items.
- A name of type `float` and a name of type `double` compare the Java values,
  so `0.1 == 0.1` can be `False` for them. As `object` values they are equal.
- `{1} & {1.0}` keeps the item of the left set.
- `s |= t` and the other in-place set operators change `s` only when the
  compiler knows that it is a set. For an `object`, `s` gets a new set, and
  another name keeps the old one.
- The text of a view comes from its static type. In an `object`, `d.keys()`
  and `d.items()` print as a set, and `d.values()` as a list.
- `[n] <= [n]` is `False` when `n` is NaN. CPython finds the same object.
- `list[int] < list[str]` is a compile error, also when one list is empty.
- `sorted` puts NaN last, and puts a small set before a large one. CPython
  gives a different order when there is a NaN or two sets with no order.
- A `float` is the Java `float`, with about 7 digits. Write `double` as the
  type when you need more.
- A name or a field keeps one number type. An `int` that goes to a `float`
  field prints as `2.0`, and `[1, 2.5]` is `[1.0, 2.5]`.
- `items[0] = 1` on a tuple is not an error, and changes the tuple.
- `len` of a `str` counts UTF-16 units. An emoji can count as 2.
- `json.dumps` of a dataclass uses the text form of `org.json`, with no space
  after `:` and `,`.
- A `dict` from a Java library can have no fixed order.
- Passing a grown local `list[T]` (`ArrayList`) to a `list[T]` parameter
  copies the elements to a Java array; mutations inside the callee do not
  affect the caller's list, and mutating a `list[T]` parameter raises
  `this list is an array and cannot be changed`.

## Functions

```python
def total(*numbers: int) -> int: ...
def make(**options: str) -> None: ...
def move(x: int, *, fast: bool = False) -> None: ...
def show(value: int | str) -> None: ...
```

- `*args`, `**kwargs`, keyword-only, and positional-only parameters.
- A union of two types. `T | None` compiles. Use `object` and `isinstance`
  for a value of any type.
- Decorators on nested functions, local classes inside functions, default
  arguments on nested functions used as values, and `lambda i=i:` defaults.
- Cross-module mutable `global` (`from other import count`) and module
  `global` variables whose type is not `int`, `str`, or `float` (such as
  objects or `None`).
- A default value that is not a literal, such as `(1, 2)` or a call. Use
  `None`, and test for it.
- `f(*items)` when more than one number of arguments fits the function, and
  `f(**options)`.

A parameter that is a list is an array, so the function cannot change it:

```python
def add(items: list[int]) -> None:
    items.append(1)
```

The error is `this list is an array and cannot be changed`. Return a new list,
or keep the list in a field. A list in a dict, such as `groups["a"].append(1)`,
has the same limit.

## Lambda

A `lambda` with parameters needs a place that gives their types: a `Callable`
annotation, a Java interface, or `key=`, `map`, and `filter`.

```python
clicked = lambda view: self.requestLocation()
```

A `lambda` for a Java interface must match one method by argument count.
`enqueue` takes `Callback`. Its `onResponse` and `onFailure` both take two
arguments, so this stays a named class:

```python
call.enqueue(lambda: self.showStatus("ok"))
```

`Callable[..., R]`, default arguments on a `lambda` (`lambda i=i: ...`), and a
keyword call of a function value do not compile.

## Expressions and statements

- Stepped slice assignment (`items[::2] = [1]`), `slice()`, and `a[1, 2]`.
- `bytearray`.
- A `yield` that receives a sent value, `yield` in a `lambda`, `yield`
  inside a `finally` block (in generators, async generators, and
  `@contextmanager` functions), and `yield from` in an `async def`,
  which CPython also rejects.
- Generator `send()`. A named generator that is not closed does not run
  its `finally` when it is garbage-collected. Call `close()`.
- Two starred targets. CPython also rejects them.

## Text formats

```python
text = f"{count:n}"
text = format(count, dyn_spec)
text = tmpl.format(count)
text = tmpl % count
```

A non-literal template (`tmpl.format(...)`, `tmpl.format_map(m)`, or
`tmpl % x`), a non-literal `format(x, spec)` spec, `*args`/`**kwargs` in
`str.format`, `"%d %s" % tuple_var`, the `z` and `n` options, `%b`,
`%.*d`, literal negative `%0*d` width, and `bytes` with numeric specs do
not compile. Dynamic negative `%0*d` width raises at run time.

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

## Builtins and modules

- `open`, `bytearray`, `memoryview`, `input`, `hash`,
  `getattr`, `setattr`, `type`, and `super` other than `super().name(...)`.
- `enumerate` as a value. It compiles in a `for` and in a comprehension with
  two names.
- `enum`, `datetime`, `random`, `os`, `pathlib`, `hashlib`, `threading`,
  `sqlite3`, `subprocess`, `pickle`, `copy`, `heapq`, and `collections`
  (`Counter`, `deque`, `defaultdict`). Use the Java or Android class.

A module that is not in the package comes from the host CPython. It often uses
forms that do not compile, so the error can name a file that is not yours.

`asyncio` is a small part of the CPython module. See [asyncio](#asyncio).
`ssl` has `create_default_context()` only, for a client. On Android API 24+,
it sets `"HTTPS"` endpoint identification; on API 21–23, it falls back to
`HttpsURLConnection.getDefaultHostnameVerifier()` before any application
data is sent. `aiohttp` defaults to `trust_env=False` (matching CPython), so
apps that relied on `HttpURLConnection` reading device proxy settings
implicitly must pass `trust_env=True` or `proxy=`.

`socket` has a TCP client: `with`, `connect`, `send`, `recv(size)`, `close`,
and `settimeout(seconds: int)`. `bind`, `listen`, `accept`, UDP, and
`makefile` do not compile. `urllib.request.urlopen` sends a GET request, with
`timeout=` in milliseconds. `Request`, POST, cookies, `URLError`, and
`HTTPError` do not exist. For full HTTP clients, use the bundled `requests`
or `aiohttp` modules.

`re` compiles, and [Python that compiles](covered.md) lists what it has.
These parts of `re` do not compile:

- `span`, `groups`, `subn`, and `findall` with more than one group, because
  they need a tuple. `findall` raises `re.error`. Use `finditer`.
- `lastindex` and `lastgroup`, because Java does not tell which group closed
  last. `template` and `purge`.
- `group(1, 2)`. Read one group in each call.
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
not call `__aiter__` on each step. `async with` compiles for classes
with an async `__aenter__` and `__aexit__`; `asynccontextmanager`
stays rejected (`aclosing` and `__aexit__(self, *args)` are supported), and
there is no traceback object.
`Promise`, awaiting a plain `Callable` value, `async def __init__`,
decorated async definitions, `yield from` in
an async generator, `-> None` with `yield`, and a return value from an
async generator stay rejected.
`anext()` rejects keyword arguments, non-async iterators, and
`AsyncIterable[T]` annotations. `async for` rejects arrays, lists,
strings, synchronous generators, objects without a usable async
iterator, and raw or malformed async iterator annotations. Concurrent
`__anext__` calls fail one promise with `IllegalStateException` instead
of racing the state machine. `Future.get()` wraps failures in
`ExecutionException`; `Promise.get()` rethrows the original throwable.
`Promise.get()` ignores interrupts through
`Semaphore.acquireUninterruptibly()`, keeps the interrupt status, and
continues. The shared pool keeps 4 ready daemon threads, grows to a hard
ceiling of 16, and queues extra tasks; `asyncio` streams and `aiohttp`
share one daemon `asyncio-select` thread over `java.nio.channels.Selector`
with non-blocking `SSLEngine` TLS. Blocking calls (`to_thread` and DNS,
with DNS capped at 4 concurrent single-flight lookups) use the I/O pool. On the UI
thread, start an `async def` without waiting; `asyncio.run`
and blocking `Promise.get()` raise `RuntimeError` there.

Two blocking cases can still stall the 16-thread pool if 16 tasks occupy
all threads at once:

1. **Waiting on a Java `Future` queued on the same pool.** API 21 `Future`
   has no callback, so `await future` blocks its thread. Use an `async def`
   or a separate Java pool.
2. **16 pool threads blocking in `Promise.get()` from a normal `def`.** They
   then run tasks of the queue. But a `get()` cannot return before the task
   that it runs ends. If that task needs the caller to go on, both wait with
   no end. Use `async def` and `await` in place of `Promise.get()`.

### asyncio

`asyncio` has `run`, `gather`, `create_task`, `sleep`, `open_connection`,
`Lock`, `Semaphore`, `BoundedSemaphore`, `Event`, `Condition`, `Queue`,
`Task`, `CancelledError`, `InvalidStateError`, `shield`, `wait_for`,
`timeout`, `TaskGroup`, `ExceptionGroup`, and `to_thread`. The streams have
`read`, `readline`, `readexactly`, `readuntil`, `write`, `drain`, `close`,
`is_closing`, and `wait_closed`. `contextlib.nullcontext` and
`contextlib.aclosing` also support `async with`. The rest does not exist.

- Tasks run on threads. There is no event loop.
  [Why our asyncio uses threads](asyncio-threads.md) says why we do not use
  `java.nio` or virtual threads. A call to an `async def` starts at once on
  a thread of the pool, and not at the `await`. Two tasks can run at the
  same moment, so two tasks that change the same object can lose a change.
  In CPython, only one task runs between two `await`s.
- Two threads can finish a task and cancel it at the same moment. So
  `sem.release()` and then `task.cancel()` can still give the permit to the
  task. In CPython, the cancel always comes first there.
- `asyncio.to_thread(f)` works, but not `from asyncio import to_thread`, and
  not a function `f` that returns `str` or another object.
- `asyncio.Queue[int]` does not compile. Write `asyncio.Queue`.
- No `except*` syntax (`except ExceptionGroup as eg:` works), no event loop
  objects, transports, `start_server`, or subprocesses.
- Long CPU loops without `await` do not preempt automatically (measured
  +18.3% overhead on Android ART; see [Why our asyncio uses threads](asyncio-threads.md)).
  Yield manually with `await asyncio.sleep(0)`.

## Classes

```python
class Both(First, Second): ...

class Temperature:
    @classmethod
    def zero(cls) -> Temperature: ...

    @property
    def value(self) -> float: ...

    @value.deleter
    def value(self) -> None: ...

@dataclass(eq=False)
class User:
    name: str
```

- Two base classes, a nested class with members, and a decorator other than
  `@property`, `@<name>.setter`, `@staticmethod`, `@contextmanager`,
  `@total_ordering`, and `@dataclass`.
- Property `@<name>.deleter`.
- `@dataclass` with `eq`, `init`, or `repr`, and a dataclass with a
  base dataclass. `frozen` and `slots` compile, but only the type checker
  stops a change of a frozen object.
- Runtime annotations and a generic `Signature`. Retrofit needs them for
  `ApiService`, so declaring it does not compile. Implementing `Callback` in a
  named class does.
- `private` and `final` members.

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
does. `functools` has only `total_ordering`. `json` reads and writes `dict`, `list`, text, numbers, `bool`, and
`None`. A dataclass with a list field or with another dataclass does not go
to JSON. `heapq`, `difflib`, `argparse`, and
`pprint` are not bundled.

`contextlib` covers `@contextmanager`, `closing`, `nullcontext`, and
`suppress`. These stay rejected:

- `@dec()`, more than one decorator, and a decorator on a class.
- Two yields, or a yield inside a loop, under `@contextmanager`.
- `suppress` given a value that is not a type name, and `ExceptionGroup`.
- `closing` on a value that is not `AutoCloseable`.
- `ExitStack`, `chdir`, `redirect_stdout`, `redirect_stderr`, and
  `asynccontextmanager`.

## Additional known limits

- Reading a conditionally born local before any assignment reads the JVM
  default (`0`/`None`) instead of raising `UnboundLocalError`; the compiler
  emits a compile-time warning.
- `a += (len(a) for ...)` reading a list while growing is unsupported.
  Passing a named Java array (such as `main`'s `args` or a local from a Java
  array method) to a mutating `list[T]` parameter is rejected; pass
  `list(arr)` to copy explicitly.
- `dict |= [("a", 1)]` (iterable-of-pairs RHS), unannotated `a = {}; a |= {...}`,
  and custom `__or__`/`__ior__` on user classes are unsupported. Mixing
  `int` and `float` values in `d1 | d2` widens to `float`.
- `gen.send(val)`, GC-time finalization of unclosed named generators,
  cross-thread `close()`, and early-exit cleanup for `islice(gen(), 1)` or
  `any(... for x in gen())` are unsupported.
- `f(*items)` into a fixed-arity function with omitted required parameters,
  `f(**options)` without `**kwargs`, Java varargs, and `lambda` with
  `*args`/`**kwargs`/defaults are unsupported.
- Cross-module constant format templates and class/local constant templates
  are unsupported (runtime dynamic and composed format specs are supported).
- Tuple keys in `KeyError`, Java-backed `e.args` on mapped Java exceptions
  (`ValueError`, `IndexError`, `StopIteration`), and `RuntimeException`
  hierarchy differences remain limited by the JVM exception model.
