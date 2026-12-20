# Facts: Implement an aiohttp client on top of requests

Each fact in "Measured" comes from a probe on 2026-12-20: OpenJDK
25.0.5.1 and `aiohttp` 3.14.3. Where the text says Android, the probe ran
on an emulator with Android 35. No phone was tested.

## Measured: the compiler

- `async with` does not compile now. `async-with` adds it.
- `await` on a class that has `__await__` is refused:
  `await requires a Promise or Future`.
- This pattern works now: a class keeps a `Promise[T]` field, and its
  `async def __aenter__` returns `await self.task`.
- Two modules can have a class with the same name.
  `aiohttp.InvalidURL` and `requests.InvalidURL` stay apart.
- `asyncio.TimeoutError` in `except` compiles, and then the program stops
  with `NoClassDefFoundError`. `requests-client` repairs the name
  lookup. `TimeoutError` alone works. It is
  `java.net.SocketTimeoutException`.

## Measured: CPython `aiohttp` 3.14.3

- The module has `request`. It does not have `get`, `post`, `put`,
  `delete`, `head`, `options`, or `patch`. `ClientSession` has them all.
- `await session.get(url)` works. `await aiohttp.request(...)` raises
  `TypeError`.
- A `total` timeout raises `TimeoutError`. It is **not** a `ClientError`.
- `ClientSession(timeout=5)` raises `ValueError`. It takes a
  `ClientTimeout`. The default is `total=300`.
- `"nohost"` and `"http://"` raise `InvalidURL`. `"ftp://x/"` raises
  another `ClientError`.
- `await resp.json()` on `text/html` raises `ContentTypeError`.
  `json(content_type=None)` skips the check.
- After `close()`, a request raises `RuntimeError("Session is closed")`.
- `release()` and `close()` of a response are not async. `close()` of a
  session is.

## Current State

- `async def` starts at the call, on a thread of a pool with no limit.
  `await` blocks its thread in `Promise.get()`, which raises the first
  error again. So a wait inside a wait cannot lock the pool. See "Why
  our asyncio uses real threads" below.
- `Py2APK/downloader.py` uses the host `aiohttp`. `ty` reads `ty-stubs/`
  before the host package, so a new `ty-stubs/aiohttp.pyi` must also have
  what that file uses.
- `ROADMAP.md` says that `aiohttp` can map to kotlin-stdlib later. This
  goal replaces that text.

## Why our asyncio uses real threads

[docs/asyncio-threads.md](../../docs/asyncio-threads.md) is the main
record, with the latest results. This part has the details for this goal.
D1 is the goal `async-suspend`, and D2 is the goal `async-nio`.

**What we have is not a real asyncio.** There is no event loop. Each
call of an `async def` takes one operating system thread from a pool with
no limit. `await` blocks the thread of the caller until the result is
there. The sockets block too. The names are those of `asyncio`, but the
work is done by threads, and threads are expensive.

**One pool, and threads are used again.** The full program shares one
`Executors.newCachedThreadPool`. The first `async def` call makes it. The
pool starts empty. A call takes a free thread. If no thread is free, the
pool makes a new one, with no limit. A thread that is free for 60 seconds
ends. A normal `def` call uses no pool thread. Tested on OpenJDK:

- 1000 calls, one after another, used 2 threads.
- 50 calls at one time used 50 threads.

So the cost is the number of calls that are **open at the same time**, not
the number of all calls. A caller that waits in `await` still holds its
thread, so each open `async def` in a chain counts.

**The cost, measured.** The program sent N requests at one time with
`templates/weather_builtin/src/__PACKAGE__/http_client.py`. The server
answered only after it had all N. OpenJDK 25.0.5.1, 2026-12-20, not
Android:

| Program | 1 request | 10 | 100 | Memory, 1 to 100 |
|---|---|---|---|---|
| Template, pool threads (now) | 23 threads | 59 | 428 | 45 to 91 MB |
| One `async def` with `urlopen` | 20 | 29 | 129 | 45 to 66 MB |
| Template, virtual threads | 29 | 32 | 33 | 47 to 58 MB |

- The template holds **four** pool threads while one request is open,
  because four `async def` calls are open at that time: the caller,
  `fetch_json`, `get`, and `reader.read`. The first three only wait.
- With 100 requests, 302 threads waited in `Promise.get()`. Only 100
  waited for the network.

So the main cost is `await`, not the socket. This is the key fact for
each option below.

On an Android 35 emulator, a chain of four `async def` calls with a sleep
of 50 ms in place of the network gave the same picture: 5, 41, and 338
pool threads for 1, 10, and 100 chains. One `await` took 47.6 µs. The
[facts of async-pool](../async-pool/facts.md) have all numbers.

**What Android cannot do.** These are limits of the platform. No compiler
can go around them:

- **No virtual threads, green threads, or coroutines.** On Android 35,
  `java.lang.VirtualThread` and `jdk.internal.vm.Continuation` do not
  exist. The only thread is an operating system thread.
- **No instruction that pauses a method.** Dalvik bytecode has no
  `suspend`, `yield`, or `resume`. All 264 opcodes in the smali of apktool
  3.0.3 were checked. A method can only return or throw, and then its
  registers are lost. JVM bytecode has none either. OpenJDK does this
  inside its runtime, and Android 35 does not.
- **No nested main loop in the public API.** Code on the main thread
  yields to the `Looper` in one way: it returns.
- Work on this has started. The AOSP source has a `Continuation` class
  since the Android 16 tag. It is internal, and `Thread.isVirtual()` still
  always returns false in `main`. Check again with each new Android.

**What a compiler can do.** It can cut the method into pieces. Before each
pause, it saves the locals in fields, and then it **returns**. When the
result is there, `run()` is called again, and a `packed-switch` jumps to
the next piece. Kotlin does this for `suspend`, because of the same
limits. Our compiler does it for `yield`, but not yet for `await`.

This works on Android. `async def foo` with two `await sleep(200)` was
written by hand in smali:
[async-suspend-example.smali](../../docs/async-suspend-example.smali). On the
Android 35 emulator:

- 10000 copies waited at the same time on **one** pool thread, and one
  timer thread. All were done in 467 ms.
- The same code also ran on the main `Looper`, as a test only. It waited
  1 second, and the `Looper` ran 189 other events. The longest gap was
  6 ms.

**Why not `java.nio.channels.Selector`?**

- Java and Android have it. `Selector`, `SocketChannel`, and
  `javax.net.ssl.SSLEngine` exist since API 1. One thread can watch many
  sockets. `AsynchronousSocketChannel` exists since API 26.
- The problem is the pause at `await`. Android cannot pause a method, and
  our compiler does not cut it into pieces yet. When a socket is ready,
  the loop must
  continue the `async def` at the line where it stopped. Our compiled
  `async def` is a normal `run()` method. It cannot stop in the middle,
  give back its thread, and continue later.
- So `Selector` alone removes only the 100 threads that wait for the
  network. The 302 threads in `Promise.get()` stay.
- `HttpURLConnection` blocks, and it has no non-blocking mode. So
  `requests` cannot run **on** the loop thread. It can run on a small
  separate I/O pool, and the loop continues the task when the result is
  there. This is option D1 below. An older version of this file said that
  `requests` cannot be used at all with an event loop. That was too
  strong.
- A full event loop with `Selector` (option D2) needs all of this:
  1. **Compiler:** `await` becomes a stop point in a state machine.
     Generators already work this way: `$state`, a `lookupswitch`, and
     locals saved in fields (`_compile_generator_body` and `_emit_yield`
     in `Py2APK/compiler_j/generators.py`). This is the part to use
     again. But `yield` is a statement there. `await` can be inside an
     expression, such as `f(await a, await b)`, so the half-done values
     must be saved too.
  2. **Runtime:** a loop with one thread, a queue of ready tasks, timers,
     a wake-up from other threads, cancellation, and a `Promise` that
     calls back.
  3. **Network:** non-blocking connect, TLS by hand with `SSLEngine`, and
     an HTTP/1.1 reader that takes the bytes in pieces. Also writes that
     wait when the socket is full (backpressure), and DNS on a helper
     thread, because `InetAddress.getByName` blocks.
  4. **Android lifecycle:** who starts and stops the loop when a screen
     opens and closes, and how a result goes to the main thread.
  5. **Behavior:** a task would start later, not at the call. One slow
     Java call in a task would stop all other tasks. Programs that work
     now could hang.
- **Kotlin shows the size of this work.** The Kotlin compiler changes
  each `suspend` function into a state machine that can continue. It is
  not only a thread pool. Also in Kotlin, blocking I/O still runs on a
  pool of threads (`Dispatchers.IO`). Py2APK has no such layer for
  `await`. So the event loop is its own compiler and runtime goal, and not
  a local change in this client.
- So both are true. Android has no cheap threads and no way to pause a
  method. A compiler can still make `await` work with a state machine, and
  ours does not do that yet.
- **One thread that waits in `select` for all sockets is possible on
  Android.** Tested on the emulator: one thread did 100 connections that
  were open at one time. It is a good plan for the future.
- Android `Selector` uses `poll(2)`, and OpenJDK on Linux uses `epoll`.
  Tested on both. For the few sockets of an app, this makes no
  difference.

**Why not virtual threads?**

- They are the best fit. A blocked virtual thread costs little memory
  and no operating system thread. Our code does not have to change: in
  the last row of the table, only the pool in `py2apk$ExecutorHolder`
  was replaced.
- **Android does not have them.** The SDK up to API 36 has no
  `Thread.ofVirtual` and no `newVirtualThreadPerTaskExecutor`. It has
  only `Thread.isVirtual()`, since API 36. Its
  [documentation](https://developer.android.com/reference/java/lang/Thread)
  says that it always returns false, "because virtual thread isn't
  implemented on Android yet". A library cannot add them, because they
  are part of the runtime.
- OpenJDK has them since Java 21. We do not use them there only, because
  the JVM tests must show what happens on Android.

**The options, for a later decision:**

| Option | Pool threads for 100 open requests | Work | Blocked by |
|---|---|---|---|
| A. Pool threads (now) | 338 | none | nothing |
| B. `async-pool`: 4 ready threads, a ceiling, a queue, and `await f()` on the same thread | 8 in the test, 16 in the plan | medium, in the compiler and the pool | nothing |
| C. Virtual threads | a few | very small: the pool | Android |
| D1. `await` as a state machine, and a limited I/O pool | 4, and the limit of the I/O pool | large, in the compiler | nothing |
| D2. D1, with a `Selector` in place of the I/O pool | 1, and a helper | very large | D1 |

- A and B are measured on Android, with chains of four calls. D1 is
  measured there too, but with a state machine written by hand. C is
  measured on OpenJDK only. D2 is tested on Android, also with code written
  by hand: 100 open HTTPS connections, one pool thread, and one `select`
  thread.
- **B** works because the caller only waits, so its own thread can do the
  work. The price: 16 requests are open at one time, and the others wait
  in the queue. With 8, 100 requests of 50 ms took 757 ms.
- **D1** removes that price. An `await` gives its thread back, and an I/O
  job never waits for another task, so the I/O pool can have its own
  limit. `requests` stays the transport. No `SSLEngine` and no own HTTP
  code are needed. Kotlin does this with `Dispatchers.Default` and
  `Dispatchers.IO`. The price: when the I/O pool is full, requests wait.
  100 requests of 50 ms took 104 ms with 64 I/O threads, and 655 ms with 8.
- **D2** can come after D1, with no second change of the compiler.

**Our choice: B first, in the goal `async-pool`.** An app sends a few
requests at one time, so a small pool is enough. It starts with 4 threads
and grows to 16 in a burst. The tests above used 8. A blocking call in an
`async def` is safe for the screen, because no `async def` runs on the UI
thread. The public names are those of CPython, so a program does not
change when we change the inside.

**Decide again when one of these is true:**

- Android has virtual threads. Use C on those devices, and B on the old
  ones.
- A program needs more than 16 open connections at one time, or long ones,
  such as WebSockets. Use D1, then D2.
- We need `task.cancel()`, or `wait_for` for any task. A thread that
  blocks in a socket cannot stop at the `await`. Use D1.

B is cheap, and it does not stop C or D.

## The weather client, and what it changes

`templates/weather_builtin/src/__PACKAGE__/http_client.py` is an HTTP
`GET` client in Python on `asyncio.open_connection`.

- It looks non-blocking, but it is not. `open_connection` uses a
  `java.net.Socket`, and `reader.read` blocks a pool thread.
- **It does not change the choice for now.** It has only `GET`, and no
  time limit, redirects, gzip, or kept connection. To use it in
  `aiohttp.py` now, we must write all that a second time, and each request
  still blocks threads.
- It must still compile after this goal
  (`tests/test_templates_compile.py`).
- **It changes the plan for option D2.** Its code uses only the stream
  interface. With a `Selector` under `open_connection`, this file works
  with no change, but `aiohttp.py` on `requests` does not. So this file
  is the start of the transport for option D2.
- It has two faults, both tested. It accepts a cut reply: the server
  said 100 bytes and sent 5, and the result was `200` and `ok`. It also
  leaves the port out of the `Host` header. Do not copy these.

## Decisions

- **Transport:** `aiohttp.py` calls `requests`, which blocks. This fits
  options A and B, because the thread of the task waits in any case. Keep
  all calls of `requests` in one private function. Option D1 can move it
  to an I/O pool, and option D2 can replace it.
- **Threads:** `async with session.get(url)` needs about three threads:
  the task, the request, and `__aenter__`. After `async-pool`, about two,
  and not more than 16 in total. These numbers are expected, not measured.
- **Start:** a request starts at the call, as each `async def` does here.
  So `gather(session.get(a), session.get(b))` runs both at the same time.
- **Body:** the full body is read before `__aenter__` returns. The
  connection is free at that time, so a lost response does not leak it.
- **Names:** each public name exists in CPython `aiohttp` 3. The user
  decided on 2026-12-20 that there is no module-level `get` or `post`,
  because the real module does not have them.

## Constraints

- All Java calls exist since Android API 1.
- Tests run with no host `aiohttp` and no host `requests`.
- Do not add a dependency, such as OkHttp or kotlin-stdlib.
- Run `touch Py2APK/stdlib` after each edit there.

## Non-Goals

Write these in `docs/not-covered.md`:

- Module-level `get`, `post`, `put`, `patch`, `delete`, `head`, and
  `options`. CPython does not have them.
- An event loop, `Selector`, virtual threads, `task.cancel()`, and
  `wait_for`. The reasons are above.
- Cookies, `auth`, proxies, connectors, TLS options, WebSockets, and the
  server.
- `resp.content`, `FormData`, and files.
- `ClientTimeout` with a field other than `total`.
- The redirect rules are those of `requests`. CPython `aiohttp` keeps
  `PUT`, `PATCH`, and `DELETE` after a 302, and stops after 10 redirects,
  not 30.
- `resp.url` is a `str`, not a `yarl.URL`.
- `RequestInfo`, the full constructors of the exceptions, and a Python
  traceback object.

Good next goals: cookies (after `requests` has them), and a streamed
download.

## Git Pin Points
- goal created: `77101cb`
- plan revised: `a84d388`
