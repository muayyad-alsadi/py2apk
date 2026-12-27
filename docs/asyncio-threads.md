# Why our asyncio uses threads

People ask: "Java has `java.nio` and cheap virtual threads. Why do you not
use them?" This file is the answer. We studied each way on 2026-12-20, and
tested the important ones on an Android 35 emulator.

## The short answer

- **Virtual threads: not possible.** Android does not have them.
- **Pausing a method: not possible.** Android has no coroutines, and
  Dalvik bytecode has no instruction that pauses a method.
- **`java.nio`: possible, but not by itself.** It tells us that a socket is
  ready. It cannot continue an `async def` that waits. For that, the
  compiler must cut each `async def` into pieces (a state machine).
  Kotlin does the same for `suspend`.
- **The two together work.** Both `async-suspend` and `async-nio` are now
  shipped and verified on OpenJDK 25 and Android API 35.

A task that waits at `await` in an `async def` keeps no thread, and all
`asyncio` streams and `aiohttp` HTTP/1.1 + WebSocket connections share one
daemon `asyncio-select` thread (`java.nio.channels.Selector`) with
non-blocking `SSLEngine` TLS. Total threads stay at or below 22 (16 pool,
4 I/O/DNS, 1 timer, 1 `select`) for 20, 100, and 500 open connections. On
the UI thread, start an `async def` without waiting; `asyncio.run` raises
`RuntimeError` there.

## The objective: few threads, many connections

**The number of threads must be small, and must not grow with the number of
open connections.** This is why we have `async-suspend` and `async-nio`. A
faster `await` is not the reason.

Think of a usual app screen: a list that opens details. The API returns a
page of 20 items. Each item starts its own image requests:

| Each item shows | Images for 20 items |
|---|---|
| A card and an avatar | 40 |
| Also 3 avatars of "liked by A, B, C and 5 others" | 100 |

So one usual screen can have 100 requests open at one time, and a fast
scroll adds the next page. These requests do almost no work. They wait.
With one thread for each open request, both choices are bad:

- **A small pool:** the images come in groups. A request that could be on
  its way waits for a free thread. One slow server can hold the threads
  that the other images need.
- **A pool with no limit:** each thread is a real thread of the operating
  system. It needs a stack and must be started. A thread that waits for a
  socket uses no CPU. But when many replies come together, many threads
  wake together. They compete for a few cores with each other and with the
  UI thread. Android has no virtual threads to make this cheap.

The way out is to not use a thread to wait:

- `async-suspend`: a waiting task is an object on the heap.
- `async-nio`: one thread waits for all the sockets.
- The pool threads run only code that has work to do. Their number depends
  on the cores, and not on the connections.

### How to measure it

Count **threads** and **open connections** together, for 1, 20, 100, and 500
requests. The server must count the connections that are open at one time.
Good: all requests are open together, and the number of threads stays the
same.

These numbers do not show it, so do not use them as the target:

- The microseconds of one `await`. A request takes many milliseconds.
- Many tasks in `asyncio.sleep`. They open no connection.
- "100 requests completed". A pool of 16 also completes them, in groups.
- The number of threads alone. It is also small when requests wait in a
  queue.

### Where we are now

Measured on 2026-12-27 after `async-nio` shipped (HTTPS with
`TCPConnector(limit=0)`):

| Requests | OpenJDK 25 open | OpenJDK 25 threads | Android API 35 threads | Android API 35 time |
|---|---|---|---|---|
| 1 | 1 | 10 (4 io, 1 sel, 1 timer, 4 pool) | 6 (1 sel, 1 timer, 4 pool) | 127 ms |
| 20 | 20 | **22** (4 io, 1 sel, 1 timer, 16 pool) | **18** (1 sel, 1 timer, 16 pool) | 501 ms |
| 100 | **100** | **22** (4 io, 1 sel, 1 timer, 16 pool) | **18** (1 sel, 1 timer, 16 pool) | 1,636 ms |
| 500 | **500** | **22** (4 io, 1 sel, 1 timer, 16 pool) | **18** (1 sel, 1 timer, 16 pool) | 7,890 ms |

For comparison, the table below is the "before" (`async-suspend`, commit
`5574306`, before `async-nio`):

2026-12-27, commit `5574306`, OpenJDK 25, plain HTTP on the same computer.
Each request is `session.get(url)` with a body of 20 KB. The server waits
300 ms before each reply. Three runs for each row gave the same threads and
connections.

| Requests | Open at one time | Pool | I/O | Timer | Our threads | First to last reply |
|---|---|---|---|---|---|---|
| 1 | 1 | 4 | 4 | 1 | 9 | 0 ms |
| 20 | 20 | 16 | 20 | 1 | 37 | 3 to 6 ms |
| 40 | 40 | 16 | 40 | 1 | 57 | 3 to 16 ms |
| 100 | **64** | 16 | **64** | 1 | **81** | 344 to 358 ms |
| 200 | **64** | 16 | **64** | 1 | **81** | about 1040 ms |
| 500 | **64** | 16 | **64** | 1 | **81** | about 2460 ms |

- One open connection is one I/O thread. The number stops at 81 only
  because the other requests wait in a queue.
- The screen with 100 images does not fit. It loads in two groups.
- `async-nio` must make "Open at one time" equal to "Requests", with no
  I/O thread for each connection. Not measured on Android yet.

## Each way that we studied

| Way | Result | Why |
|---|---|---|
| Virtual threads | **Not possible** | On Android 35, `java.lang.VirtualThread` and `Thread.ofVirtual` do not exist |
| The JDK class `Continuation` | **Not possible** | It is internal, and it does not exist on Android 35 |
| An instruction that pauses a method | **Not possible** | None of the 264 opcodes in the smali of apktool 3.0.3 does this |
| Yield to the main `Looper` in the middle of a method | **Not possible** | The only way is to return, and then the registers are lost |
| A signal with `kill(2)` and a handler | **Not useful** | The handler runs on the same thread, on top of the function. See "Signals" |
| `Selector` only | Not enough | It saves the threads that wait for a socket. In our test, 302 of 402 waiting threads waited in `await` |
| A state machine only | **Works** | 10000 waiting copies of one `async def` used one pool thread and one timer thread |
| A state machine and `Selector` | **Works** | See the test below |
| `AsynchronousSocketChannel` (API 26) | Not tested | It also calls back, so it also needs the state machine. `Selector` is there since API 1 |
| `android.net.http.HttpEngine` (API 34) | Not tested | It calls back, so it also needs the state machine. Our templates start at API 21 |
| `HttpURLConnection`, `urlopen` | Blocks | One thread for each open request. It has no other mode |
| OkHttp | Blocks | `enqueue` uses a thread pool too. `maxRequests` is 64 |

## The options, with numbers

Threads for 100 open requests. Each request is a chain of four `async def`
calls.

| Option | Pool threads | State |
|---|---|---|
| A. A pool with no limit, and `await` that blocks | 338 on Android | before `async-pool` |
| B. 4 to 16 threads, a queue, and `await f()` on the same thread | 16 on OpenJDK | `async-pool` |
| C. Virtual threads | a few | Android does not have them |
| D1. `await` as a state machine, and an I/O pool | 4 to 16, and 4 to 64 I/O | now (`async-suspend`) |
| D2. D1, with a `Selector` in place of the I/O pool | 1, and a helper | goal `async-nio` |

- A on OpenJDK, with the weather client: 428 threads in the process and 91
  MB for 100 requests. 302 of them waited in `Promise.get()`, and only 100
  waited for the network. So the main cost was `await`, not the socket.
- The price of B: 16 requests are open at one time, and the others wait.
- D1 with code written by hand, on Android: 100 requests of 50 ms took 104
  ms with 64 I/O threads, and 655 ms with 8.

## The test: HTTPS with no blocked thread

100 copies of an `async def` each sent two HTTPS requests, one after the
other. The server answered only when all 100 connections were open.

- **One** pool thread ran all 100 copies. **One** more thread waited in
  `select`. The process went from 7 threads to 9.
- 100 connections were open at the same time. 200 of 200 requests were
  correct. TLS used `SSLEngine`, with a check of the certificate and the
  host name.
- The time was 7.7 to 9.6 s. The same work with 100 blocking threads took
  8.2 to 9.3 s. So the test server or the emulator set the speed, and the
  non-blocking way was not slower.

The `async def` was written by hand in smali:
[async-suspend-example.smali](async-suspend-example.smali). The network
code was a small test in Java. It did not test slow DNS, compression,
redirects, or a connection that is used again. No phone was tested.

## Signals

A signal with `kill(2)` does pause a function, and a handler gets control.
But this does not free the thread:

- The handler runs on the **same thread**, on the same stack, on top of the
  function. The function continues only when the handler **returns**. So the
  waiting function still holds the thread. Tested on Android 35 with a C
  program: the function did no work while the handler ran.
- To leave the function and run other work, we need a new stack and a
  switch of the stack in C code. The Android runtime does not know such a
  stack. Its garbage collector must find all objects on the stacks of its
  threads, so the app can crash. This part was not tested.
- Java cannot set a signal handler on Android. `Os.kill` (API 21) can send
  a signal, but `sun.misc.Signal` does not exist. So we need C code for
  each processor type. Py2APK makes only DEX.
- A handler may not call Java, and may call only a few C functions.
- Android uses signals itself: `SIGQUIT` for the ANR report, `SIGUSR1` for
  the garbage collector, and SIGSEGV for `NullPointerException`.

Go uses a signal only for a goroutine that runs too long without a pause.
It is not how a goroutine waits. See "What we can copy from Go".

**One useful part: cancellation.** A signal can wake a thread that blocks in
a socket. Java already does this for us. When another thread closes the
socket, Android sends an internal signal to the blocked thread. Tested:
`read` stopped with `SocketException` after 1.1 ms. `Thread.interrupt` did
not stop it. So a future `task.cancel()` can close the socket. It needs no
signal of our own.

## What we can copy from Go

Read from the source of Go 1.25, on 2026-12-20. A goroutine is cheap because
Go makes its **stack**, and not the operating system. It starts at 2 KB and
can grow. To pause (`gopark`), Go saves a few registers and takes another
goroutine from a queue. The thread never waits.

A signal is a small extra. After 10 ms of work with no pause, Go sends
`SIGURG`. The handler does not switch. It changes the saved state, so that
the goroutine calls the scheduler itself after the handler returns. The
source says why: a switch inside the handler would use one thread for each
stopped goroutine.

We cannot copy the stacks. ART owns the stack of each thread. But we can
copy the rest:

| Go | Py2APK | Goal |
|---|---|---|
| Threads that run, one for each core | 4 ready threads, up to 16 | `async-pool` |
| Queue of ready goroutines | Queue of ready tasks | `async-pool` |
| Stack of the goroutine | Object with the saved locals | `async-suspend` |
| `gopark` and `goready` | Return from `run()`, and back to the queue | `async-suspend` |
| Network poller with `epoll` | One thread in `select` | `async-nio` |
| A new thread when a call blocks, up to 10000. Then the program stops | No new thread. The task waits in the queue | `async-pool` |
| Signal after 10 ms | Decided: no (see below); use `await asyncio.sleep(0)` | `async-suspend` |

The difference: in Go, each function can pause. In our design, only an
`async def` can pause, and only at an `await`. Python has the same rule.
The optional check adds one more place: a loop in an `async def`.

To copy the stacks too, we need our own runtime in native code: a compiler
to machine code for each processor type, a garbage collector, and JNI for
each call of an Android class. That is a new product, and not a change of
this one.

## Measured with `aiohttp`, before `async-suspend`

These numbers are old. For the numbers of now, see "Where we are now".

On OpenJDK 25 with the 4-to-16 prefork pool (`async-pool`), starting 1, 10,
and 100 concurrent `async with session.get(url)` calls against a local
server that answers each request after 30 ms gives:

| Concurrent requests | Completed | Pool threads |
|---|---|---|
| 1 | 1 | 5 |
| 10 | 10 | 16 |
| 100 | 100 | 16 |

The pool never exceeds its ceiling of 16 threads; extra requests wait in the
queue.

## Loop preemption check (`Decided: no`)

We measured a 100-million-iteration integer loop (`s += i`) with and without
a preemption check on OpenJDK 25 and Android API 35 (`emulator-5554`):

| Option | OpenJDK 25 | Android API 35 (ART) |
|---|---|---|
| Baseline (no check) | 78.41 ms (+0.0%) | 127.86 ms (+0.0%) |
| `System.nanoTime()` every turn | 4363.31 ms (+5464.9%) | — |
| Stride 4096 + `System.nanoTime()` | 79.77 ms (+1.7%) | 152.99 ms (+19.7%) |
| `volatile` tick every turn | 78.47 ms (+0.1%) | 281.40 ms (+120.1%) |
| Stride 4096 + `volatile` tick | 78.59 ms (+0.2%) | 151.20 ms (+18.3%) |

**Decided: no.** On Android ART, even the fastest check adds +18.3% overhead
(over the 5% gate). Yield manually inside long CPU loops with
`await asyncio.sleep(0)`.

## Measured with `async-suspend`

This table shows the cost of `await`, and that a waiting task keeps no
thread. It has **no network**, so it says nothing about connections. For
threads and connections, see "Where we are now".

These numbers are from commit `5574306`. After it, an `await` of a function
of the same file that never waits is a plain call: about 0.001 µs on OpenJDK
when the code is warm. Not measured again on Android.

| Test | OpenJDK 25 | Android API 35 |
|---|---|---|
| One `await` of a small `async def` | 0.802 µs | 0.751 µs |
| Chain of four `async def` calls | 1.714 µs | 2.642 µs |
| 10,000 waiting tasks (`sleep`) | 10,000 done, 18 threads, +13.42 MB | 10,000 done, 18 threads, +12.56 MB |

## What always needs a thread

- **Real threads run all code, in each design.** Kotlin also uses real
  threads. While a task waits at `await`, its state machine holds only an
  object on the heap and no thread.
- **Some Java calls always block:** files, SQLite, `InetAddress.getByName`,
  `HttpURLConnection`, and most Java libraries. Py2APK runs these on a
  dedicated I/O pool (4 ready daemon threads, ceiling 64, via
  `asyncio.to_thread`, `asyncio` streams, and `aiohttp._exchange`), just as
  Kotlin uses `Dispatchers.IO`.

## What not to try again

- A library or a compiler trick for virtual threads. They must be part of
  the Android runtime.
- Signals, or a switch of the stack in C code.
- `Selector` under the `asyncio` of now, with an `await` that blocks. Most
  threads stay.
- A second pool, or a monitor that adds threads, to avoid a deadlock. Both
  were tested. See the facts of the goal `async-pool`.

## When to look again

Check these with each new Android version:

- `Thread.isVirtual()`. Its
  [documentation](https://developer.android.com/reference/java/lang/Thread)
  says that it always returns false, because Android has no virtual
  threads. The AOSP source has a `Continuation` class since the Android 16
  tag, so work has started. With virtual threads, our code needs almost no
  change: in a test on OpenJDK, only the pool was replaced, and 100 open
  requests used 33 threads, not 428.
