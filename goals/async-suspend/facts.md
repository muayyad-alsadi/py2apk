# Facts: `await` gives its thread back

Read [docs/asyncio-threads.md](../../docs/asyncio-threads.md) first. It
says why a state machine is the only way on Android.

## Measured

2026-12-20, emulator with Android 35. The `async def` was written by hand:
[async-suspend-example.smali](../../docs/async-suspend-example.smali). It
is the target. The compiler writes the same logic in Jasmin, and D8 makes
the DEX code. The compiler part does not exist yet.

| Test | Result |
|---|---|
| 10000 copies wait at the same time, one pool thread | done, 467 ms for two waits of 200 ms |
| 100 tasks wait for a signal, ceiling 1 | done. With a blocking `await`: deadlock |
| Short task behind 100 sleeps of 60 s, ceiling 1 | done, 1 ms |
| An error in the awaited task | goes to the caller |
| The same code on the main `Looper`, as a test | the `Looper` was never stopped for more than 6 ms |

## The design

- A class for each `async def`, with `state`, the saved locals, the
  `Promise` that it waits for, and its own result `Promise`.
- `Promise.then(task)` returns false when the result is there. Then the
  code goes on with no pause. If not, `run()` returns.
- `complete` puts each waiter in the queue of the pool. It never runs a
  waiter itself, so a long chain does not fill the stack.
- `state` and all fields are written **before** `then`. After `then`,
  another thread can already run the next piece. So the code after a true
  result only returns.
- `asyncio.sleep` uses one timer thread for the full app.

## The AST processor

Decided and tested by hand on 2026-12-21, at commit `294e307`, OpenJDK
25.0.5.1. A processor of `ast-passes` writes each `async def` that has an
`await` as a generator. The compiler of today compiled this form:

```python
p = slow(a + i)          # was: total += await slow(a + i)
if not p.is_done():
    yield p              # the task gives its thread back
total += p.get()         # does not block: the result is there
```

`return v` becomes `result.complete(v)` and a bare `return`.

| Program | Result |
|---|---|
| The form above in a loop, 40 tasks on one driver thread | the same text as CPython |
| The same, with `try`/`finally` around the `yield` | the same text as CPython |
| The same, with `try`/`except` around the `yield` | `VerifyError`. `generator-try-except` repairs this |

Not tested: `return` in `try`/`finally` after the rewrite, an async
generator (it needs two kinds of `yield`), and a task that starts on the
thread of its caller.

- The processor runs in pass 2, children first. So `async with` is
  already `try`/`finally` with `await` when it runs.
- The signature does not change: `foo(a) -> Promise[int]`.
  `_emit_async_wrapper` still makes the `Promise`. The task calls
  `next()` of the generator in place of the body.
- An `async def` with no `await` keeps the code of today.
- An `await` in an expression: the processor first saves each value to
  its left in a new local, from left to right. `and`, `or`, and
  `x if c else y` become `if` statements, so a side that does not run is
  not awaited.
- The generators make the state machine. There is no second one.

## Optional: a long loop gives others a turn

Not tested yet. 16 tasks that calculate for a long time can keep all 16
threads. Then a short task waits. Go stops a goroutine after 10 ms with a
signal. We cannot do that, but the compiler can put a check in each loop:

```python
async def count(n: int) -> int:
    total = 0
    for i in range(n):
        total += i          # no await here
        # added by the compiler, in simple form:
        # if this piece ran for 10 ms and the queue is not empty:
        #     save the locals, go to the end of the queue, return
    return total
```

- It uses the same pause as `await`. The only new part is that the task
  puts itself back in the queue.
- It pauses only when another task waits in the queue.
- Reading the clock in each turn can be too slow. Options: read it once in
  N turns, or let the timer thread set a flag, as Go does.
- **No check inside a `with` that is not `async with`.** It can hold a Java
  lock that belongs to the thread, and the task can continue on another
  thread.
- It works only for loops in an `async def`. A normal function, a
  comprehension, and a Java call cannot pause.
- CPython changes task only at an `await`. Our tasks already run at the
  same time on several threads, so a program cannot depend on that today.

## What is hard

**Difficulty: challenging.** It was "very challenging" before the AST
processor. Now the generators make the state machine. They have faults
with `try`/`except` today. The goal `generator-try-except` repairs them,
and it does not wait for this goal. These parts stay hard:

- **An `await` inside an expression,** such as `f(await a(), await b())`.
  The stack must be empty at the pause. So the processor first saves each
  half-done value in a local, from left to right. Then each `yield` is a
  statement, as the generators need.
- **An `await` in `try`, `except`, `finally`, and `with`.** The jump must
  go back into the same `try`. The saved error of an `except` or a
  `finally` must also survive the pause. `generator-try-except` refuses
  `yield` in `finally`. This goal must add it, because `async with` puts
  an `await` in `finally`.
- **Faults that show only sometimes.** The next piece can start on another
  thread before the first one has returned. A normal test can pass many
  times and still miss this.
- **A task can continue on another pool thread.** So a Java lock that
  belongs to a thread (`ReentrantLock`, `synchronized`) must not be held
  at an `await`. `asyncio.Lock` must not block a thread: it keeps a list of
  waiters.
- **`asyncio.run`** still blocks its caller, as in CPython. On the UI
  thread it is an error (`async-pool`).

## Constraints

- All Java calls exist since API 21.
- Programs do not change. All async tests of now must still pass.
- The speed stays: `await` of a small function that does not wait must not
  be slower than after `async-pool` (0.35 µs on the emulator).

## Non-Goals

- `Selector`. That is `async-nio`.
- `asyncio.Event`, `Queue`, `Condition`, `wait_for`, and `task.cancel()`.
  They become possible, and each one is a good next goal.

## Git Pin Points
- goal created: `a84d388`
