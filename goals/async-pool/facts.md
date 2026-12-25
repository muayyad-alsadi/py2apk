# Facts: A fast async pool: ready threads, a ceiling, no deadlock

The tests in this file used a ceiling of 8. The user then chose the shape of
Apache httpd: 4 ready threads, and a ceiling of 16. The rules are the same
for each number.

## The UI thread is never blocked

An Android app has one UI thread (the main `Looper`). If it stops for
about 5 seconds, Android shows "App Not Responding" (ANR). So this is the
first rule of this goal:

> **No `async def` body runs on the UI thread, and the UI thread never
> waits for one.**

| What the UI thread does | What happens |
|---|---|
| Calls `self.show_weather()`, with no wait | The task goes to the queue. The call returns at once. A pool thread runs the body |
| `await` | Not possible. `await` is only allowed in an `async def`, and that body already runs on a pool thread |
| `asyncio.run(...)` | It **blocks the UI thread now**. After this goal, it raises an error that says what to do |
| Shows the result | `runOnUiThread(lambda: ...)`, as in `templates/weather_builtin` |

So "the same thread" in this file always means **the same pool thread**.
The UI thread only puts work in the queue.

Measured on the Android 35 emulator. The main thread of the test was the
UI thread, and the body of the task took 50 ms:

| Time on the UI thread | Now | This design |
|---|---|---|
| Start one task, pool is ready | 0.02 to 0.03 ms | 0.02 to 0.04 ms |
| Start 100 tasks | 20 to 30 ms | 1.4 to 1.9 ms |
| First task of the app | 1.6 ms | 2.6 to 5.5 ms |
| `asyncio.run` | blocked 56 ms | blocked 56 ms |

- In each test, the body ran on a pool thread.
- 20 to 30 ms is more than one frame (16 ms), so the old pool can make
  the screen stop for a moment. The new one does not.
- The first task is slower, because in this test the first call started
  the pool, and the UI thread started all four threads. Step 1 of the
  design removes both causes.

**Why not a side pool with one thread?** The pool of this goal is the side
pool, and all work from the UI goes into its queue. With only one thread,
requests run one after another: 10 requests of 50 ms take about 500 ms,
not 100 ms. One slow server also stops all other work of the app.

## The design

1. **Ready threads.** The pool starts 4 threads before the first async
   call, and never ends them. It can grow to 16. A thread above 4 that is
   free for 60 seconds ends. See "The shape comes from Apache httpd".
   - A class or module with an `async def` starts the pool in its static
     start code (`<clinit>`). An Activity class loads before `onCreate`,
     so the threads are ready for the first click. This is not tested.
   - That code can run on the UI thread. So it starts one thread, and
     that thread starts the others.
   - An app with no `async def` has no pool, and pays nothing.
2. **A hard ceiling and a queue.** With 16 busy threads, a new task waits
   in a queue. It does not get a new thread. There is no exception. See
   "How to build the pool".
3. **`await f()` stays on the same pool thread.** The caller is an
   `async def`, so it already has a pool thread, and it only waits. That
   thread does the work. No queue and no second thread. CPython does the
   same: `await f()` does not make a new task.
4. **A waiter helps.** When a task waits for a task that is still in the
   queue, it takes that task and runs it. So a waiter never waits for
   something that has no thread. Only a pool thread helps. The UI thread
   never does.

**Rejected: a monitor that adds threads.** An older version of this plan
had one. When the queue stood still, it added threads. With 100 tasks that
wait for a signal, it made 101 threads. That is a pool with no ceiling,
and it only hides the fault. The user rejected it on 2026-12-20. Do not
add it again.

## The shape comes from Apache httpd

The user chose this on 2026-12-20. The prefork design of httpd has been used
for many years, and an app has the same kind of load: a few requests most of
the time, and sometimes a burst.

| httpd prefork | This pool | Why |
|---|---|---|
| `StartServers` | 4 ready threads (`n`) | The first request does not wait for a new thread |
| `MinSpareServers`, so never zero | It never goes below 4 | The next request is also fast |
| `MaxRequestWorkers` | 16 at most (`a*n`) | A burst gets more workers, but the device is not flooded |
| `MaxSpareServers` | A thread above 4 ends after 60 free seconds | A burst does not cost memory for all time |
| `ListenBacklog` | The queue, with no limit | More work than workers is normal. It waits for its turn |

Example: the avatar and the settings use the 4 ready threads. Then a list
with 30 pictures opens. The pool grows to 16, and 14 pictures wait in the
queue. After 60 quiet seconds, the pool has 4 threads again.

- **The order is: ready threads, then grow, then the queue.** httpd does
  this. A normal `ThreadPoolExecutor(4, 16, ...)` with a queue of 64 does
  not: it fills the queue first. Tested with 30 tasks: it stayed at 4
  threads, and 26 tasks waited. With the `offer` below, it had 16 threads,
  and 14 waited. Both went back to 4.
- **One difference: the queue has no limit** (the user decided this on
  2026-12-20). httpd can refuse a stranger, and the browser shows an error.
  Here the caller is the app itself, and `gather` of 100 tasks works in
  CPython. The queue is a linked list: 24 bytes for each task that waits,
  and nothing when it is empty. Only the threads have a ceiling.
- The caller must not run the refused task itself (`CallerRunsPolicy`). On
  the UI thread, it is an ANR. On a pool thread, the caller can hold a
  `Lock` that the task needs, and then both are locked.
- **Load of the CPU.** A thread that waits for a socket sleeps (state `S`).
  Linux counts only threads that run (`R`) or wait for a disk (`D`) in the
  load. Tested with 400 threads in `recv`: all were in `S`, and no thread
  was counted as blocked. The load comes when many answers arrive at the
  same time, and all threads wake and parse. The ceiling limits that.

## How to build the pool

The idea comes from the user: **do not check if there is room. Send the
task, and act when the pool refuses it.** So the state of the pool cannot
change between a check and an action. No new pool class is needed:

- One Java `ThreadPoolExecutor`: 4 core threads, 16 at most, 60 seconds.
- Its queue is a `LinkedTransferQueue` (API 21) where `offer` calls
  `tryTransfer`. So `offer` gives the task to a free thread, or refuses.
- When `offer` refuses, the Java pool makes a thread, up to 16.
- With 16 threads, the pool calls its `RejectedExecutionHandler`. The
  handler puts the task in the same queue with `put`. The queue has no
  limit, so no task is lost.

The first form of the idea had two pools: 4 to 8 threads with a queue of
16, and one more thread with a queue with no limit for the tasks that the
first pool refuses. Tested on Android 35:

| Test | Two pools | Two pools, and step 4 | One queue, and step 4 |
|---|---|---|---|
| 100 requests of 50 ms | 3841 ms | 3839 ms | 656 ms |
| 9 copies of `foo` | **locked** | 613 to 863 ms | 709 to 713 ms |
| 40 tasks with `async for` | **locked** | 576 ms | 168 ms |
| Random programs | **locked** | passed | passed, also with 1 thread |
| 40 tasks wait for a signal | **locked** | **locked** | **locked** |

- A queue with no limit means that **sending** a task never blocks. It
  does not stop a deadlock, because the threads lock when they **wait**
  for a result. Step 4 repairs that.
- The second pool is slow. Of 100 requests, 76 went to its one thread, and
  the 8 other threads had nothing to do. With one queue, all threads take
  from it.

## What the queue costs

Almost nothing, and the cost does not grow with the queue. The queue holds
a reference to the task. It copies nothing and serializes nothing, because
all threads are in one process.

Measured on 2026-12-20, Android 35 emulator, two runs. All 8 threads were
busy, and 100000 empty tasks went into the queue:

| | This design | 8 fixed threads, plain queue | Own linked list |
|---|---|---|---|
| Put one task, queue is empty | 0.32 to 0.34 µs | 0.26 to 0.36 µs | 0.25 to 0.34 µs |
| Put one task, 99000 wait | 0.13 to 0.16 µs | 0.16 to 0.17 µs | 0.11 to 0.15 µs |
| Memory for each task that waits | 24 bytes | 16 bytes | 0 |
| Take one task and run it, 8 threads | 0.7 µs | 0.5 µs | 2.1 to 2.2 µs |
| Wake a free thread | 270 µs | 205 µs | 206 to 224 µs |

- 100 tasks that wait use 2.4 KB for the queue. This is without the task
  and its `Promise`, which each design needs.
- Waking a thread costs much more than the queue. Each design pays it.
- **A queue with a limit is more expensive.** With 8 threads and a queue
  of 16, 76 of 100 tasks were refused. Each refusal made an exception, and
  took 49 µs. Our handler makes no exception.
- **No queue at all is not possible.** When 8 threads are busy, the ninth
  task must wait in a list, or fail, or block its caller. The caller can
  be the UI thread.
- **8 fixed threads with no queue, and the ninth task goes to a pool of
  one thread** (idea of the user, 2026-12-20). It works for a few tasks.
  The small pool needs a queue too, and only its one thread takes from it.
  The refusal used a handler, so it made no exception. Android 35
  emulator, two runs, 50 ms for each task:

  | Tasks at one time | 8 threads, and a pool of 1 | 8 threads, one queue | 9 threads, one queue |
  |---|---|---|---|
  | 9 | 51 ms | 101 ms | 52 ms |
  | 20 | 604 ms | 151 ms | 151 ms |
  | 100 | 4635 ms | 655 ms | 605 ms |
  | 9 copies of `foo`, no help | **locked** | **locked** | not tested |
  | 9 copies of `foo`, with step 4 | 504 ms | 605 ms | 504 ms |

  The reason: with 20 tasks, 12 go to the one thread and run one after
  another, and the 8 other threads are free after 50 ms.
- **Never call `queue.remove(task)`.** It searches the queue: 200 to
  210 µs with 10000 tasks. A waiter that helps sets a flag on the task
  (`compareAndSet`). The pool later finds the flag, and drops the task.
- Do not call `LinkedTransferQueue.size()` in the pool. It counts the full
  queue each time.
- The task is shared, not copied. If a program changes a `dict` after it
  starts the request, the request can send the changed data.

## Why `await` cannot lock this pool

**The hard example.** `foo` starts 10 network tasks and waits for all of
them. A program starts 9 copies of `foo`. 8 copies take all 8 threads, and
80 network tasks are in the queue.

- With a simple pool, this locks up. Each `foo` waits for tasks that can
  never get a thread. Tested: **locked**.
- With step 4, the thread of each `foo` does not sleep. It takes its own
  network task out of the queue and runs it, then the next one. So each
  `foo` can finish its 10 tasks alone. Then the ninth copy starts.

| 9 copies of `foo`, Android 35, 50 ms for each network task | Result |
|---|---|
| Now, no ceiling | 81 ms, 100 threads |
| Limit of 8 only | **locked** |
| Steps 3 and 4, ceiling 8 | 90 of 90 done, 661 ms, 8 threads |
| Steps 3 and 4, **ceiling 1** | 90 of 90 done, 4541 ms, 1 thread |

It works with one thread, so the number 8 is not what makes it safe.
Step 4 does.

The general reasons:

- With steps 3 and 4, a task that waits with `await`, `gather`, or
  `async for` waits only for a task that already has a thread. The last
  one in such a chain does not wait, so it ends, and then the others end.
- **Each wait must help, with no exception.** In a test build, the steps
  of an async generator went to the queue, but the waiter did not help.
  40 tasks with `async for` **locked** with a ceiling of 8. After the
  waiter helped, they took 166 ms with 8 threads.
- A random test on OpenJDK ran 3000 programs with more than a million
  tasks: children, waits for other tasks, and 4 locks. No deadlock with a
  ceiling of 1, 2, 3, and 8. 500 programs also passed on Android, with a
  ceiling of 1 and 8. The simple pool locked in the first program.
- `asyncio.Lock` is safe for the same reason: the task that holds it
  already has a thread. The same task must release it. Waiters cannot fill
  the pool before the holder: the first one that runs is the holder.
- **Help uses the stack of the waiter.** 3000 tasks, each made and awaited
  by the one before it, work now. In a Java model (OpenJDK 25,
  2026-12-25) with the default stack, a ceiling of 1 passed 900 and
  overflowed at 1500. With a stack of 8 MB, 50000 passed.
- A program can still lock itself: A waits for B, and B waits for A. It
  also locks in CPython. No pool can repair it.

## What this goal does not solve

A task that waits still keeps its thread. So two things can stop the pool
when they take all threads of the pool at the same time:

1. **They wait for a signal from a task in the queue.** Examples: a
   `Promise` that another task completes by hand, a Java
   `CountDownLatch`, or a lock that another task releases. Tested:
   **locked**.
2. **They never end.** Example: 8 background loops with
   `while True: await asyncio.sleep(60)`. The other tasks wait for all
   time. Tested with sleeps of 5 s: a short task waited 5 s.

3. **They wait for a Java `Future` whose work is in our queue.** The
   waiter cannot find the task, so it cannot help. In the model, two such
   tasks with a ceiling of 2 **locked**. Use an `async def`, or run the
   `Future` on another pool. Do not call `run()` on the `Future` from the
   waiter: it can belong to a pool with its own thread rules.

With an `await` that blocks, a hard ceiling cannot avoid this. Our
`asyncio` has no `Event`, `Queue`, or `Condition` now. Do not add them
before the next goal. But `Semaphore(0)`, and a `Lock` that another task
releases, are also signals, and they came with `async-with`. 20 tasks that
wait for a `Semaphore(0)` finish now (JVM and CPython, 2026-12-25), and
lock with a ceiling of 16. This is a regression that we accept until
`async-suspend`, which gives `Lock` and `Semaphore` a list of waiters.

**The real solution: `await` gives its thread back.** Then a task that
waits holds memory, and no thread. The compiler makes a state machine, as
it does for generators. Tested on Android, with a state machine written by
hand, one pool with a hard limit, and one timer thread:

| Test | Ceiling 8 | Ceiling 1 |
|---|---|---|
| 100 tasks wait for a signal | done, 1 ms | done, 1 ms |
| A short task behind 100 sleeps of 60 s | done, 1 ms | done, 1 ms |
| 9 copies of `foo` | done, 605 ms | done, 4538 ms |

[async-suspend-example.smali](../../docs/async-suspend-example.smali) shows the code for one
`async def`. 10000 copies of it waited at the same time on one pool thread.

The pool never had more threads than the ceiling. Only a raw Java call
that blocks, such as `CountDownLatch.await`, can still stop a thread. It
also stops the loop in CPython.

This is the goal `async-suspend`. It comes after this one. The pool, the queue,
and the ceiling stay.

## Measured

2026-12-20, emulator with Android 35, x86_64, 6 cores, `dalvikvm64`. This
is the real Android runtime on a desktop processor. No phone was tested.
OpenJDK 25.0.5.1 gave the same picture. The test used code from Py2APK,
changed by hand. No product code has changed.

A chain is four `async def` calls, one inside the other. The last one
sleeps 50 ms in place of the network. `gather` starts the chains.

| Pool threads | Now | This design |
|---|---|---|
| 1 chain | 5 | 4, all ready |
| 5 chains | not tested | 6 |
| 10 chains | 41 | 8 |
| 100 chains | 338 | 8 |

| Time | Now | This design |
|---|---|---|
| One `await` of a small function | 47.6 µs | 0.35 µs |
| 10 chains | 52 ms | 102 ms |
| 100 chains | 60 ms | 757 ms |

| Deadlock test | Limit of 8 only | This design |
|---|---|---|
| 10 chains | **locked** | passed |
| 60 tasks with one lock | **locked** | passed, 8 threads |
| 20 tasks wait for a signal | **locked** | **locked**. See "What this goal does not solve" |
| Short task behind 10 sleeps of 5 s | waits 5 s | waits 5 s |

- **Ready threads alone do not help much:** 41.6 µs for one `await`, and
  341 threads for 100 chains. The slow part is the change from one
  thread to another. Step 3 removes it.
- One new thread takes about 0.45 ms on Android.

## The price

With a ceiling of 16, 16 tasks can wait for the network at one time. The
others wait in the queue. With a ceiling of 8, 100 requests of 50 ms took
757 ms. 16 was not measured.

A long `asyncio.sleep`, or a connection that stays open, keeps one thread
of the pool until it ends.

## Later: `java.nio`, with one thread for `select`

**It is possible on Android.** A test on the same emulator had 100
connections open at one time, and one thread with one `Selector` did all
of them. Nothing else waited for the network.

The plan for that design: one thread only waits in `select`. When a socket
is ready, the task goes to the queue, and the threads of the pool do the
work. No thread waits for the network, so the price above goes away.

Android has no coroutines and no instruction that pauses a method. So the
compiler must do that part:

1. `await` must give its thread back and continue later. It needs a state
   machine, as our generators already have. This is the first step, and
   it is useful without `java.nio`.
2. Then non-blocking TLS (`SSLEngine`), HTTP, and DNS.

This goal does not block that plan. The ready threads, the queue, and the
ceiling stay. The [facts of aiohttp-client](../aiohttp-client/facts.md#why-our-asyncio-uses-real-threads)
have the full comparison.

## Current state

- `_await_promise` in `Py2APK/compiler_j/async_await.py` writes the call,
  and then `py2apk/Promise/get()`.
- `_emit_async_wrapper` makes a `Promise` and a `Class$async$N` task, and
  calls `py2apk/submit`. The body is a private method of the task class.
- The pool is one `Executors.newCachedThreadPool`, made on first use
  (`_EXECUTOR_HOLDER_JASMIN` in `Py2APK/compiler_j/module.py`). It has no
  ceiling, and it ends each thread after 60 free seconds.
- `submit` has four callers: `_emit_async_wrapper`,
  `_async_generator_class`, `_async_generator_aclose_lines`, and
  `anext_default`. The two generator callers send the same object for each
  step, so the "started" flag cannot be on that object.
- `await super().m()`, `super().m() + 10`, and `await self.m()` with `m`
  only in a base class do not compile (tested 2026-12-25).
- A `def` that returns a `Promise` can replace an `async def`, and the
  right method runs. `m$direct` must keep this.
- An error in a task that nobody awaits prints nothing. CPython prints the
  traceback to `stderr`.
- `_emit_clinit` writes nothing for a class with no static fields.
  `weather_builtin` has such a class.
- `LinkedTransferQueue.put` does not call `offer`, so the handler cannot
  loop (checked with `javap`, OpenJDK 25).
- No template blocks the UI thread. All slow work in `templates/` is in an
  `async def`, and no template calls `asyncio.run`. Checked by reading, on
  2026-12-20.
- `docs/covered.md` shows a pool for each Activity with
  `Executors.newSingleThreadExecutor()` and `newFixedThreadPool(4)`. Both
  start with zero threads, and the example never stops them. A reader
  will copy this.

## Constraints

- **The body of `asyncio.run` runs on a pool thread**, never on the
  thread that called it. `_Run` in
  `Py2APK/compiler_j/comprehensions.py` is a kind of `await`, so a change
  to `await` also changes it. The first test build had this fault.
- **`asyncio.run` on the UI thread is an error.** So is each other wait
  for a `Promise` that is not done. Tests on the JVM have no
  `android.os.Looper`, and `dalvikvm64` has no main `Looper`. The check
  must work in both.
- The check is only for our `asyncio`. A normal `def` with `time.sleep` or
  a long loop on the UI thread still blocks it. For network work there,
  Android raises `NetworkOnMainThreadException`.
- A subclass can replace an `async def` with another one, or with a `def`
  that returns a `Promise`. The method of the real class must run.
- Old `.j` files do not have the new methods. A project and the stdlib
  cache that an older Py2APK compiled must compile again. The compiler stamp in
  `Py2APK/stdlib_cache.py` does this.
- Deep chains now use one stack. CPython stops at 1000 levels with
  `RecursionError`.
- A `ThreadPoolExecutor` with a normal queue does not grow above its core
  size until the queue is full. The queue and the handler in "How to build
  the pool" change this order to "4 ready, then 16, then the queue".
- Run `touch Py2APK/stdlib` after each edit there.

## Non-Goals

- A monitor, or any other way to go above the ceiling.
- `await` as a state machine. It is the next goal.
- `Selector` (the goal `async-nio`) and cancellation (it needs
  `async-suspend`).
- `asyncio.run` at module level, and a nested `async def` that uses an
  outer `Semaphore`. The goal `compiler-gaps` has them.

## Git Pin Points
- goal created: `a84d388`
- goal first verification passed: `2cc4301`
- goal last verification passed: `2cc4301`
