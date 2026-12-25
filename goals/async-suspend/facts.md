# Facts: `await` gives its thread back

Read [docs/asyncio-threads.md](../../docs/asyncio-threads.md) first. It
says why a state machine is the only way on Android. The code facts were
checked again on 2026-12-25, at commit `eab4ad8`, after `async-pool`.

## Measured on Android

2026-12-20, emulator with Android 35. The `async def` was written by hand:
[async-suspend-example.smali](../../docs/async-suspend-example.smali). It
is the target. The compiler part does not exist yet.

| Test | Result |
|---|---|
| 10000 copies wait at the same time, one pool thread | done, 467 ms for two waits of 200 ms |
| 100 tasks wait for a signal, ceiling 1 | done. With a blocking `await`: deadlock |
| Short task behind 100 sleeps of 60 s, ceiling 1 | done, 1 ms |
| An error in the awaited task | goes to the caller |
| The same code on the main `Looper`, as a test | the `Looper` was never stopped for more than 6 ms |

## What the code does today

- `await f()` of a known `async def` calls `f$direct`. The body runs on the
  thread and the stack of the caller, with no `Promise` and no queue
  (`_await_promise`, `_emit_async_direct`). `async for` uses
  `$anext_direct` and `$aclose_direct`. **A direct call cannot pause.**
- A call through the queue is much slower. On the JVM, about 5 µs against
  almost nothing for a direct call. The prototype of `async-pool` measured
  47.6 µs against 0.35 µs on Android.
- `_has_yield` decides what an async generator is. It is read in
  `module.py`, `indexer.py`, and `generators.py`.
- A generator ends with `NoSuchElementException`, and turns the same error
  of the user into `RuntimeError("generator raised StopIteration")`.
- `_try_statement` writes the `finally` body more than one time: for the
  normal end, for an error, and for each `return`, `break`, and `continue`.
  But `_compile_generator_body` makes one resume label for each `yield` in
  the source. So the second copy has no label. This is the cause of
  `yield in finally is not supported`.
- Generators already have a field `$inject`. An error in it is raised at
  the place of the pause.
- `gather` is not a function. `_await_result` knows it by its name.
- These forms work today, and must still work: `await` in a comprehension
  and in its `if`, in a `while` test, in `1 < await f() < 3`, in an
  f-string, in a ternary, and in a nested `async def`. A probe printed the
  same as CPython for each one.

## The design

### Each `async def` has one entry that can pause

- `m$enter(args)` replaces `m$direct`. It makes the task object, and runs
  the first piece on the thread of the caller. It gives back the task
  object, which is done (a value or an error) or paused. Kotlin does the
  same with `COROUTINE_SUSPENDED`.
- `await f()` calls `f$enter`. If the task is done, the code goes on, with
  no queue and no `Promise`. If it is paused, the caller registers itself
  with `then`, and pauses too.
- **All** `async def` methods have `$enter`, also those with no `await`. A
  subclass can replace one with the other, and the caller sees only the
  base class. A normal `def` that returns a `Promise` gets a bridge, as
  `_emit_async_override_direct` makes now.
- `create_task`, `gather`, and a call with no `await` still use the public
  method and the queue.
- Async generators get the same entry in place of `$anext_direct` and
  `$aclose_direct`.

### The processor only moves, and the writer decides

- One processor on `ast.AsyncFunctionDef` puts each `await` in a statement
  of its own. It writes a private node, `_Suspend`, and not an `ast.Yield`.
  So `_has_yield` stays false for a normal `async def`, and an async
  generator can hold both: a `yield` of a value, and a pause.
- The processor does not know types. The writer decides at `_Suspend`:
  `$enter`, a `Promise`, a class with `__await__` (the helper of
  `aiohttp-client`), `gather`, or a Java `Future`. It also passes on the
  type that the code expects, for `Future` and `rejected(...)`.
- `_ExitTrue` and `_ExcArg`, which `async_with` writes, must stay around
  the value.
- An `await` in an expression: each value to its left goes first into a new
  local, from left to right. A constant, an empty list or dict, and a
  lambda stay where they are. They have no side effect, and in a local they
  lose the expected type.
- `and`, `or`, and `x if c else y` become `if` statements, so a side that
  does not run is not awaited. A `while` test becomes `while True` with a
  `break`, and keeps its `else`. A comprehension becomes a loop.
- The code of the generators makes the state machine. There is no second
  one.

### The driver ends the task

- `return v` saves `v` in a field and leaves the body. The driver completes
  the `Promise` **after** the body has ended, so each `finally` has run.
  Tested by hand: with `complete` at the `return`, the waiter went on
  before `finally`, and an error in `finally` was lost.
- A task does not use the end signal of a generator. The driver reads a
  field `$done`. An error of the body, also `NoSuchElementException`, goes
  to `fail` with no change. If not, a class with its own `__anext__`
  breaks.
- `state` and all fields are written **before** `then`. After `then`
  another thread can already run the next piece. So the driver does nothing
  after `then` gives true.
- `Promise.then(task)` gives false when the result is there. Then the code
  goes on with no pause.
- `complete` puts each waiter in the queue of the pool. It never runs a
  waiter itself, so a long chain does not fill the stack.

### Code that still blocks

`Promise.get()` in a normal `def` cannot pause. On a pool thread it runs a
task that has not started. After this goal, that task can pause, and then
the thread waits for another thread. With all threads in this state, the
pool locks. This works today, so it must not break:

- `get()` runs the task in **blocking mode**: at each pause, the driver
  waits for the result on this thread, and goes on. This is what happens
  now. It is a design, and not tested yet.
- One case stays: 16 threads block in `get()`, and each waits for a task
  that has started and is paused. Write it in `docs/not-covered.md`.
- `_AnextDefaultTask` and the `aclose` path of the runtime use `then`, and
  do not block.

### Cancel

- Cancel goes to the innermost wait: a task that waits for another task
  cancels that one too, and `gather` cancels all its items. CPython has the
  same rule. `asyncio.shield` stops it.
- The error goes in with `$inject`. One `compareAndSet` decides between
  the result and the cancel, so a task is never resumed two times.
- A task that runs gets the error at its next pause.
- `CancelledError` extends `Throwable`, so `except Exception` does not
  catch it. CPython has the same rule.
- A Java call that blocks is not stopped. Its result is dropped. For a
  request, close the connection: in a test on Android, `read` stopped after
  1.1 ms when another thread closed the socket.

### A pool for calls that block

After this goal, a task that waits costs no thread, but a request still
blocks one. So blocking calls get their own pool, as `Dispatchers.IO` in
Kotlin:

- 4 ready threads after the first use, a ceiling of 64, and a queue.
- Its jobs never wait for a task, so it cannot lock.
- [docs/asyncio-threads.md](../../docs/asyncio-threads.md) says no to "a
  second pool to avoid a deadlock". This one is not for that. It runs only
  calls that block.
- Measured on Android with code written by hand: 100 requests of 50 ms took
  104 ms with 64 I/O threads, and 655 ms with 8.

### A long loop gives others a turn

16 tasks that calculate for a long time keep all 16 threads, and a short
task waits. The compiler can put a check in each loop of an `async def`:

```python
for i in range(n):
    total += i
    # added by the compiler, in simple form:
    # if this piece ran for 10 ms and the queue is not empty:
    #     save the locals, go to the end of the queue, return
```

- It uses the same pause as `await`. The task puts itself back in the
  queue. It pauses only when another task waits.
- Reading the clock in each turn can be too slow. The timer thread can set
  a flag, as Go does, or the code reads the clock once in N turns.
- No check inside a `with` that is not `async with`. It can hold a Java
  lock that belongs to the thread.
- CPython changes task only at an `await`. Our tasks already run at the
  same time on several threads, so no program can depend on that.
- `await asyncio.sleep(0)` is the way to do it by hand. It works on both.

## What is hard

**Difficulty: challenging.**

- **Faults that show only sometimes.** The next piece can start on another
  thread before the first one has returned. A normal test can pass many
  times and still miss this.
- **A pause in `try`, `except`, `finally`, and `with`.** The jump must go
  back into the same `try`. The saved error of an `except` or a `finally`,
  and a value that `return` holds, must also survive the pause.
- **A task can go on, on another pool thread.** A Java lock that belongs to
  a thread must not be held at an `await`. Nothing finds this today, so it
  becomes a compile error.
- **`asyncio.run`** still blocks its caller, as in CPython. On the UI
  thread it is an error (`async-pool`).

## Constraints

- All Java calls exist since API 21.
- Programs do not change. All async tests of now, and those of
  `aiohttp-client`, must still pass.
- The speed stays: `await` of a small function that does not wait must not
  be slower than before this goal, on the same emulator and on the JVM. On
  the JVM, `async-pool` measured 0.157 µs. It has no number from Android
  for the final code, so measure before the first change.

## Non-Goals

| Not here | Where, or why |
|---|---|
| `Selector`, non-blocking TLS and HTTP | `async-nio`. It needs this goal |
| `await` on a Java `Future` with no thread | Never. `Future` has no callback in API 21. It blocks as now |
| `except*` | Not planned. It is a statement of the language, and not a part of `asyncio`. `except ExceptionGroup` works |
| Event loop objects, transports, `start_server`, subprocesses | Never. There is no event loop, and an app is a client |

## Git Pin Points
- goal created: `a84d388`
- goal first verification passed: `d1a9472`
- goal last verification passed: `d1a9472`
