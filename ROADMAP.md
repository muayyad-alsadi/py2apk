# ROADMAP.md

The build pipeline is Python AST to Jasmin (`.j`), then `jasmin.jar`,
`.class`, R8, `.dex`, apktool, and uber-apk-signer. A later backend
may emit Smali and hand that straight to apktool. Facebook ReDex is a
possible optimizer for that Smali, not part of the current pipeline.

## Done

* `py2apk init`, `fetch_jars`, `fetch_platform`, `compile`, `build`, and
  `setup` run. `build` signs with `~/.local/share/py2apk/default.keystore`
  and writes `dist/<name>.signed.apk`. If `jars.db` is missing,
  `build` fetches before it compiles.
* Compile signatures come from the project's `jars.db`. The compiler does
  not keep hard-coded method, constructor, field, or interface tables.
* `fetch_jars` reads `deps.txt`. `--extra-index-url` adds a Maven
  repository. Google Maven and Maven Central are always searched after
  that. An `.aar` contributes its `classes.jar`.
* `fetch_platform` downloads the SDK stub for `targetSdkVersion` into
  `~/.cache/py2apk/platforms/<api>/`. That jar is an R8 `--lib` input. It
  is not dexed. Direct and transitive dependency jars are R8 program inputs.
* `build` shrinks the app and its dependencies with R8 in release mode. It
  keeps manifest classes, custom views, and what `proguard-rules.pro` names.
  `build --debug` does not shrink or rename.
* Member indexes are SQLite files beside the cached jars. The project
  `jars/` directory holds dependency symlinks only.
* `async-suspend` is shipped. The shared `Promise` runtime (`complete`,
  `fail`, `get`, `is_done`, `then`, `cancel`, `cancelled`, `done`,
  `result`, `exception`, `add_done_callback`), module helpers
  `resolved`/`rejected`, a 4-to-16 compute pool (`submit`), and a 4-to-64
  I/O pool (`submit_io`) exist in `py2apk.py`. `async def` and `await`
  lower to suspending state-machine `Promise` subclasses with `$enter` fast
  paths so paused tasks hold no thread. `asyncio` ships `Event`,
  `Condition`, `Queue`, `Task[T]`, `CancelledError`, `shield`, `wait_for`,
  `timeout`, `TaskGroup`, `ExceptionGroup`, `to_thread`, and I/O-pool
  streams (`readexactly`, `readuntil`). Async generators lower to synthetic
  `$agen$N` state machines that suspend across `await` and `yield`
  (including `yield` in `finally`).
* `function-defaults` is shipped. Project functions, methods,
  constructors, generators, and `@contextmanager` callables take
  trailing `int`, `float`, `bool`, and `str` literal defaults. Calls
  fill omitted trailing positional and keyword arguments. A class with
  no `super().__init__` call passes the default values of its project
  base constructor.
* `closures` is shipped. Pass-2 processors hoist nested functions
  (including recursive, sibling-calling, nested generators, nested
  `async def`, and method-local functions), box `nonlocal` and mutable
  captures in single-field box classes, lower `int`/`str`/`float` module
  `global` variables, and hoist generator expressions and `enumerate()`
  in value position to top-level generators.

## Not done

* A Smali backend, and any ReDex pass over that Smali.
* Resource shrinking. R8 removes code only.
* Python `asynccontextmanager` is not implemented yet.
* `async-nio` is shipped. `asyncio` streams (`open_connection`, `start_tls`,
  `StreamReader`, `StreamWriter`), `aiohttp` streaming HTTP/1.1 with
  `TCPConnector` keep-alive pooling, and `ws_connect` (`ws://`/`wss://`) run
  over one daemon `asyncio-select` thread (`java.nio.channels.Selector`) with
  non-blocking `SSLEngine` TLS and single-flight DNS (capped at 4 concurrent
  lookups). Total threads stay at or below 22 for 20, 100, and 500 open
  connections.
* The rest of `asyncio`. It has tasks, time limits, cancellation, locks,
  queues, `TaskGroup`, and NIO streams. These parts are missing:
  * An event loop. Today each task runs on a thread of the pool, so two
    tasks can change the same object at the same moment.
  * `start_server`, transports, and subprocesses.

  [The asyncio limits](docs/not-covered.md#asyncio) has the details.
  [Why our asyncio uses threads](docs/asyncio-threads.md) has the study of
  `java.nio`, virtual threads, and the plan.
* API availability beyond invokes, static fields, and class references:
  extension SDK levels and `deprecated` and `removed` diagnostics.
  Invokes, catalog static field reads (`getstatic`), and platform class
  references already reject APIs newer than `minSdkVersion`; see
  `docs/covered.md`.
* A distinct `compileSdkVersion`. Resolution follows the platform jar
  for `targetSdkVersion`.
* A separate system or hidden API surface. The stub jar is the public
  SDK surface.
* `just lint` includes `Py2APK/stdlib` and `templates`. Templates
  ignore listener arguments and the helloworld `if not name`.
  `just check` typechecks `Py2APK` (including `Py2APK/stdlib`) and `tests`
  with `--error-on-warning`, `strict-equality-semantics`,
  `missing-type-argument`, `redundant-condition`, and
  `unused-ignore-comment`.
* Remaining `ty 1.0` strictness checks for a follow-up pass: enable
  `strict-generic-narrowing` (narrowing `tuple`/`dict` lookups in
  `Py2APK/classfile.py` and `Py2APK/cli_fetch_platform.py`),
  `unsound-return` (typed boundaries for `struct.unpack_from`, `argparse`
  handlers, `yaml.safe_load`, and `defusedxml` in `Py2APK/classfile.py`,
  `Py2APK/cli.py`, and `Py2APK/cli_fetch_platform.py`), and
  `disjoint-cast` with a `Py2APK/stdlib/**` override (where
  `cast(int, text[i])` is an intentional JVM `char` codepoint cast).
* The typed language subset is still the one the templates use, plus
  f-strings and the `java.lang` aliases in the sections below. Keyword
  arguments are not implemented. `try`, `raise`, and `with` compile.
  An expression `lambda` can implement an interface that has one method.

## Type checking

The user command is `py2apk check`. It refreshes the `.pyi` stubs for
every Java package in `jars.db`, then runs `ty check` when `ty` is on
`PATH`. It does not compile or write an APK. `ty` is a soft dependency:
`setup`, `init`, `fetch_jars`, `compile`, and `build` do not need it.
`py2apk compile` stays the authority for this language. The templates
pass both, and a test keeps that true.

`check` writes the stubs of each jar one time, in the cache beside the jar.
All projects share them, and `typings/` has only links. A missing index tells the user to run
`fetch_jars`. Stubs for the imported packages alone were not enough:
`chart.getDescription().setEnabled(False)` needs a class that no file
imports. API 34 with OkHttp and Gson is 7,379 classes and 64,250 methods.
The stubs are 8 MB. To write them takes 2 s, one time for each computer,
and `ty check` on the weather app takes 0.2 s, because ty reads only the files that it
needs.

mypy was not picked. A plugin cannot invent `android.widget` before a
file is found. A launcher can import mypy and patch `FindModuleCache`
and `FileSystemCache.read` so the shells come from sqlite, then use
`get_attribute_hook` for signatures. That patch is private, it must
invent constructors and base classes, and the incremental cache reloads
those names unless it is disabled. The same `TextView` answers come
from the stubs without that patch.

## Format specs not covered

F-string format specs (alignment and fill `<`/`>`/`=`/`^`, sign `+`/`-`/` `,
`#`, `0`, literal and nested `int` width and precision, `,`/`_` grouping,
types `s`, `d`, `b`, `o`, `x`, `X`, `e`, `E`, `f`, `F`, `g`, `G`, `%`, `c`,
omitted type, and `!s`/`!r`/`!a` conversions), attribute, index, and call
fields, literal-template `str.format`, `str.format_map`, `format()` with a
literal spec, and constant-template `%` formatting (including `%(name)...`
mappings, `*` width/precision, and `%ld`/`%hd`/`%Lf`) now compile through
`String.format(Locale.ROOT, ...)` and `py2apk` helpers.

Still out of scope: dynamic format specs (`format(x, spec_var)` /
`f"{x:{spec_var}}"`), non-literal templates (`tmpl.format(...)` / `tmpl % x`),
`*args`/`**kwargs` in `str.format`, `z` and `n` format options, `%b`,
`%.*d`, and `!a`/`%a` on non-scalar types.

## Names that stay Java

These are not aliased. The Java call is what you write.

[Python that does not compile](docs/not-covered.md) has the full list.

* `map` of more than one sequence, and `filter(None, xs)`.
* `range`. `range(stop)`, `range(start, stop)`, and
  `range(start, stop, step)` lower to an `int` generator and compile.
  The result is not a CPython `range` object.
* `open`. Modes, encoding, and Android storage paths do not match a
  `FileInputStream` constructor.
* `frozenset` and `bytearray`.
* A list parameter that the function changes. The parameter is an array.
  A list that the method owns and changes is an `ArrayList`.
* `pickle`. There is no Java counterpart, and it is the wrong
  serialization tool on Android.
* `pathlib`. `/` is not an expression, and `Path` methods do not match
  `java.nio.file.Path` one for one.
* `os`. Process-global state. Separators and Android filesystem roots
  differ from CPython.
* `hashlib`. `sha256(data).hexdigest()` is a pipeline.
  `MessageDigest` is `getInstance`, `update`, then `digest`.
* `threading`. `Thread(target=fn)` needs a keyword and a callable.
  Listener classes are already the Java shape.
* The rest of `asyncio`. The event loop is not `android.os.Looper`.
* `sqlite3`. DB-API `connect` and `cursor` do not match
  `android.database.sqlite.SQLiteDatabase`.
* `subprocess`. `Popen` argv and shell behavior do not match Android
  process APIs.
* `copy`. `copy` and `deepcopy` walk a Python object graph.
  `Object.clone` is shallow and usually not public.
* `enum`. A Python enum is a class body. A Java enum is a different
  declaration.
* `dataclasses` other than `@dataclass` and `field`.
* `random`. Module-level state. `java.util.Random` is an instance the
  caller constructs.
* `heapq`. `heappush(heap, item)` takes the list as an argument.
  `PriorityQueue` is methods on an object.
* `collections.deque`. `append` and `popleft` versus `addLast` and
  `removeFirst`. `maxlen` has no `ArrayDeque` counterpart.
* `str.split`. A non-empty literal separator is quoted and split
  with limit `-1`. Any other single argument stays regex `split`.
* `str.join`. `sep.join(parts)` calls `py2apk.str_join`. It does
  not call `String.join`.

`socket` and `urllib` are not in that list. They are a `java.net`
translation, below. `base64` is also a later alias,
not part of the first slice. `re` is a translation, in the next section.

## Python re and java.util.regex

`Py2APK/stdlib/re.py` ships. It is a translation, not an alias, because the
libraries differ in these points:

* Anchors. Python `re.match` is start-anchored, `re.search` finds
  anywhere, and `re.fullmatch` is the whole string. Java flips two of
  those names: `Matcher.matches()` is the whole string, `lookingAt()` is
  start-anchored, and `find()` is search. A multiline `^` in Java does not
  match after the last newline.
* Replacement text. Python `re.sub` treats the replacement as mostly
  literal (`\1`, `\g<name>`). Java `replaceAll` treats `$` and `\` as
  special. The module builds the text itself, and quotes it.
* Named groups. Java permits no `_` in a name, and Android 5 has no named
  groups. The Java pattern has numbered groups, and `Pattern` has the names.
* Digits. Python `\d` is Unicode by default. Java `\d` is ASCII unless
  `UNICODE_CHARACTER_CLASS` is set, which needs API 24. On Android it is
  always Unicode. The module writes `\p{Nd}` or `0-9`.
* Split. Python `re.split` keeps text from capturing groups. Java
  `String.split` drops it.
* Result. Python returns an immutable `re.Match`. Java `Matcher` is
  stateful and is not safe to share, so `Match` is a copy.
* `re.escape` writes the same text as CPython. `Pattern.quote` writes
  `\Q...\E`, which is not Python syntax and does not work in a set.

Later: the tuple methods (`span`, `groups`, `subn`), a function as the
replacement, and inline flags.

## java.net

Prefer `java.net`: `Socket`, `URL`, `HttpURLConnection`, and
`InetAddress`. Do not lower network code to OkHttp, and do not lower it
to kotlin-stdlib by default. `aiohttp` is shipped in `Py2APK/stdlib/aiohttp.py`
over `requests` and `HttpURLConnection`, with all network I/O behind one
private `_exchange` seam running on the I/O pool (4 to 64 threads, cancel
disconnects the socket, `ClientTimeout.total` stops blocked reads) so
`async-nio` can replace it later without adding dependencies.

For every alias that does ship, the Python spelling and the Java
spelling compile to the same Jasmin. Skip an alias only when a name
collision makes that impossible: the Python name is already a method on
that receiver, or it shadows a type the file imported.

`socket` and `_socket` are the shipped `InetAddress` and TCP client
`Socket` slice (`AF_INET`, `AF_INET6`, `SOCK_STREAM`, `SOCK_DGRAM`,
`inet_aton`, `inet_ntoa`, `gaierror`, and `socket` with `connect`,
`send`, `recv`, `close`, `settimeout`). `bind`, `listen`, `accept`,
UDP, `makefile`, and `_ssl` stay later slices.

`urllib.request.urlopen` is the shipped `HttpURLConnection` slice: one
blocking GET with `timeout` (in milliseconds, `0` for no timeout,
backed by `function-defaults`), `read`, `headers.get`,
`status`/`getcode`, `url`/`geturl`, `close`, and `with`. The remaining
follow-up slice is `urllib-errors` (`URLError` / `HTTPError`).

The `requests` module is shipped too. It is a blocking client over
`HttpURLConnection`, with redirects, sessions, cookies, `auth=`, `files=`,
`proxies=`, and the CPython exception names. See
[covered](docs/covered.md#requests) and
[not covered](docs/not-covered.md#requests).

The `weather_okhttp_gson` template keeps OkHttp and Gson, because it shows
how to add a Java library. That is an authored dependency, not
the compiler's translation of `urllib` or `socket`.

## Pure Python, later

`while`, integer `+`, `-`, `*`, `//`, `%`, a valued `return`,
subscript, ordered `int` comparisons, and `for` compile. `break`,
`continue`, and a loop `else` compile. `for` walks an array, an
`ArrayList`, a slice of either, a same-type tuple, a generator, or
`range`. A method
that contains `yield` compiles to a class that implements
`java.util.Iterator`. `-> T` is the element type. `next` is erased to
`Object`, then boxed or `checkcast` back to `T`. `Stream` is not that
lowering. `*args` still waits. The same gate covers
third-party packages. C-accelerated or asyncio-only code is not.
Network behavior that can be a `java.net` alias is an alias, not a
copied CPython module.

`import foo` uses `src/foo.py`, then `Py2APK/stdlib/foo.py`, then the
host `.py`. `Py2APK/stdlib/*.py` is the fallback and the helpers the
compiler calls. `py2apk.slice_start` and `slice_stop` normalize both
a `for` slice and a value slice. `py2apk.chr` is the one method that
builds a one-character `String`. Their Jasmin is cached in
`~/.cache/py2apk/stdlib_j/`. The packaged fallback is `itertools`, `bisect`, `fnmatch`,
`html.escape`, `urllib.parse` (`quote`, `urlencode`, `urlsplit`),
`urllib.request` (`urlopen`), `socket`, `_socket`, `textwrap`, `shlex`,
`colorsys`, `calendar`, `re`, `json`, `asyncio`, `ssl`, and `fractions`.

Do not precompile `heapq` (a `PriorityQueue` wrapper, if one is ever
wanted), `difflib`, `argparse`, or `pprint`.

## Java listeners

`compile` accepts one class per file. An expression `lambda` implements
the interface method whose argument count matches, such as `Runnable`,
`OnClickListener`, or `TextWatcher.afterTextChanged`. The other methods
on that interface return immediately. A Java statement lambda
(`() -> { ... }`) is still a named class. `okhttp3.Callback` also needs
a named class: `onResponse` and `onFailure` both take two arguments.
Prefer `async def` for background work because its shared pool already
starts 4 ready threads. `Executors` and `Handler` need no alias. If you
use a Java pool directly, share one pool across the app rather than
creating one per Activity.

```python
class AppPool:
    pool: ExecutorService = Executors.newFixedThreadPool(4)


class MainActivity(Activity):
    mainHandler: Handler

    def onCreate(self, state: Bundle) -> None:
        self.mainHandler = Handler(Looper.getMainLooper())
```

Fields stay uninitialized annotations. `private` and `final` are not
emitted. Jasmin is `invokestatic Executors/newFixedThreadPool(I)...`,
`putfield`, then `Looper/getMainLooper`, `new Handler`, and
`invokespecial <init>(Landroid/os/Looper;)V`.

`executor.execute` and an expression `lambda` both end as `new` of the
listener, `invokespecial <init>`, then
`invokeinterface ExecutorService/execute(Ljava/lang/Runnable;)V`.
`Handler.post` is
`invokevirtual Handler/post(Ljava/lang/Runnable;)Z`.

Expression lambdas are emitted as a synthetic
class, not `invokedynamic`. The parameter type from `jars.db` must be
that interface. Captured names, including `self`, become constructor
fields taken at the `new`. That is Java's effectively-final capture,
not CPython's late binding. A `void` listener pops the expression. A
listener that returns a value returns that expression when the types
match. An authored method still accepts only a bare `return`.

A helper that returns the response string is blocked on that value
`return`. `if response is not None` compiles as `ifnull`. `==` and
`!=` compare numbers and objects. When one side is a constant, that
constant is already the left Jasmin operand. `is` and `is not` are
jumps inside `if` and `while`. `while body is not None` branches and
does not keep the test. `missing = body is None` and
`saved = body is None` store a boolean. `same = left == right`,
`ready and count > 2`, and `not flag` also store `0` or `1`.
`left == mid == right` evaluates the middle once. `is` between two
numbers is rejected. `fetchUser`'s `try` is
blocked because there is no `.catch` yet. Python
`except Exception as error` will become
`.catch java/lang/Exception from start to end using handler`. The
success and failure methods stay in a named class, like `onResponse` and
`onFailure` of `okhttp3.Callback`.

## Callback is not a with statement

`onResponse` and `onFailure` look like the two arms of a context
manager. They are not, and a `with` block is the wrong spelling.

A `with` body runs now, on the calling thread. `__enter__` runs before
the body. `__exit__` runs after the body, both on success and on an
exception. That is Java try-with-resources: acquire, use, then release.
`Response`, `ResponseBody`, and streams can use that spelling later.
`open` still does not, because modes and Android paths do not match a
constructor.

`Call.enqueue` returns before the network finishes. Later, on a
background thread, Java calls exactly one of `onResponse` and
`onFailure`. `onFailure` is not cleanup after `onResponse`. The UI
update is a second hop through `Handler.post`. It is not the exit of
the request. A `with` body would also run on the thread that is
drawing, and Android rejects network work there.

The nearer Python spelling is two functions, and it is not implemented:

```python
client.newCall(request).enqueue(
    lambda call, response: self.showStatus(text),
    lambda call, error: self.showStatus("failed"),
)
```

That would lower an interface with two methods. A `lambda` still
cannot hold `if` or several statements, so a real response body stays
a named class that implements `Callback`. The `weather_okhttp_gson`
template does not need one: an `async def` calls `execute()` on a worker
thread.

```python
self.executor.execute(lambda: self.mainHandler.post(
    lambda: self.result.setText(text)
))
```

That form is the expression chain. An `if` / `else` body does not fit
in a Python `lambda`.

Retrofit's `enqueue(new Callback() { ... })` is the same named class.
Declaring `ApiService` is not. Retrofit reads a Java interface at
runtime, including `Call<User>` and `@GET` / `@Path`. This compiler
emits `.class` and `.implements`, never `.interface`, and it rejects
decorators. The later Jasmin is `.interface`, a runtime-visible
annotation, a parameter annotation, and a `Signature` attribute so
`Call<User>` survives erasure. Without that signature Retrofit cannot
see `User`.

## A function is not a value

A `Callable[[...], R]` value compiles. It is an abstract class named
`py2apk$fn$...` with `call`, not `java.util.function.Function`. A
stored `lambda`, a module function, and a returned function use that
class. An unannotated `lambda` with parameters does not, because those
parameters cannot carry types.

`Thread(target=fn)`, a general decorator (`f = decorator(f)`), and
`callback(*args, **kwargs)` stay rejected. `map`, `filter`, and
`sorted` with `key` compile for one sequence. `@contextmanager` is a
rewrite of one yield, not a function
value. A keyword call of a function value is rejected. A local that
is assigned again cannot be captured.

Java 8 `Function<T, R>` is `.apply(t)` and takes one argument. This
compiler does not box that interface. A decorator would still need a
call object with `args` and `kwargs`, and keyword matching at a Java
call does not build it.
