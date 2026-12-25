# Plan: A fast async pool: ready threads, a ceiling, no deadlock

Read [facts.md](facts.md) first. It has the design in four steps, why it
cannot lock up, and the numbers.

## Phase 1 — `await` on the same thread

- [x] Run `sila prime` and record the time. Run `sila recall` for
      `Promise`, `await`, and `executor`. Record each query and its match
      count. Run `ripwire . --impact=_await_promise` and
      `--impact=_emit_async_wrapper`. Run
      `PYTHONHASHSEED=0 just jasmin-snapshot`.
- [x] Write failing tests in `tests/test_async_await.py`. In a chain of
      four `async def` calls, each call sees the same
      `Thread.currentThread()`. In `gather(a(), b())`, the two run at the
      same time: each waits until the other has started.
- [x] Repair two forms that do not compile now, because the rest of this
      phase needs them:
      - `super().m()` inside an expression: `await super().m()`,
        `x: int = await super().m()`, and also `super().m() + 10` in a
        normal `def` (`unsupported builtin super`). Give the call its type
        and its `Promise` element. Test `None` and `int` results, and
        three levels of classes.
      - `await self.m()` when only a base class has `m` (`await requires a
        Promise with known element type`). The lookup in
        `_promises_for_owner` must walk the base classes, also in another
        module.
- [x] Record in the index which methods are `async def`, also for other
      modules and for the packaged stdlib. A `def` that returns a
      `Promise` is not one. An async generator (`async def` with `yield`)
      is not one.
- [x] Write a second method, `m$direct`, for each `async def`, also in the
      packaged stdlib (`asyncio.sleep`, `Lock.acquire`, `__aenter__`,
      `__aexit__`, the streams). It has the same parameters, runs the body
      on this thread, and gives back the value or raises the error.
      Compile each body one time. It stays in the task class: `m$direct`
      makes the task object and calls its `$body`, with no `Promise` and
      no queue. `run()` calls its own `$body`, and never
      `self.m$direct()`. That call is virtual, so `super().m()` would loop.
- [x] When a normal `def` replaces an inherited `async def`, also write
      `m$direct` in that class. It calls `m()`, waits with
      `Promise.get()`, and restores the type. Without it, the body of the
      base class runs. Test it with the two classes in two modules.
- [x] `await m(...)` calls `m$direct` when `m` is a known `async def`.
      Cover a function, a method, an inherited method, `super().m()`,
      default and keyword arguments, and a call into another module. All
      other cases keep `Promise.get()`.
- [x] The body never runs on the caller of a normal `def`. Add tests that
      compare thread names: a call with no `await` from a normal `def`,
      and `asyncio.run`. In both, each function of the chain runs on a
      pool thread. `_Run` must not use `m$direct`.
- [x] A wait on the UI thread raises `RuntimeError`, before it blocks:
      `asyncio.run() would block the UI thread. Call the async function
      without waiting, and use runOnUiThread for the result`.
      - `asyncio.run(f())` checks the thread before it evaluates `f()`,
        so no task starts. Test that the body did not run.
      - `Promise.get()` has the same check for a `Promise` that is not
        done, and an `await` of a Java `Future` has it too. A `Promise`
        that is done gives its result.
      - Find the `Looper` one time and keep it. `dalvikvm64` has the class
        but no main `Looper`, so `myLooper() == getMainLooper()` is
        `null == null`. Test that the main `Looper` is not `None` first.
      - Test on the JVM with a small fake `android.os.Looper`: one with a
        main thread, one that gives `None`, and one run with no such class.
- [x] Tests for the cases that can go wrong:
      - A subclass replaces `m` with an `async def`, and with a `def` that
        returns a `Promise`. Call both through a variable of the base type.
      - An error goes through three levels, with the same class and the
        same message, and `finally` runs at each level.
      - A result of `int`, `float`, `bool`, `str`, a list, and `None`.
      - `f(await a(), await b())`, and an `await` in a loop with
        `try`/`except`.
      - A chain of 900 levels ends with a result. All levels now share
        one stack.
- [x] Add `tests/idioms/await_chain.py`. It prints the same text on the
      JVM and on CPython.
- [x] Commit this phase by itself under `perf:` with
      `[goal: async-pool]`.

## Phase 2 — The pool

- [x] Keep the pool in its own holder class (`py2apk$ExecutorHolder`), so
      a program with no `async def` starts no thread when `py2apk` loads.
      Write it in Jasmin in `Py2APK/compiler_j/module.py`, as now. The
      catalog of the stdlib has no `ThreadPoolExecutor`,
      `LinkedTransferQueue`, `TimeUnit`, or `RejectedExecutionHandler`, so
      Python would need new rows in `Py2APK/stdlib_cache.py` and in
      `tests/_compile_helpers.py`.
- [x] 4 ready threads, up to 16, then the queue. Build it as in "How to
      build the pool" in facts: a `ThreadPoolExecutor`, a
      `LinkedTransferQueue`, and a handler that puts the refused task in
      the same queue. The ceiling is hard: no code path goes above it. The
      queue has no limit. Write two named constants in one place: `n = 4`
      ready, and `a * n = 16` at most.
- [x] For tests, read the system properties `py2apk.pool.max` and
      `py2apk.pool.idle_ms` one time, when the pool is made. The defaults
      are 16 and 60000. The ready count is `min(4, max)`, because Java
      refuses 4 ready threads with a ceiling of 1.
- [x] The thread factory makes a `py2apk$PoolThread`: a daemon `Thread`
      with a name (`py2apk-1`) and a stack of 8 MB. `Promise.get` finds a
      pool thread with one `instanceof`. Help runs a chain of tasks on one
      stack: with the default stack and a ceiling of 1, 1500 tasks
      overflowed on the JVM. Test 3000 tasks, each made and awaited by the
      one before it, with a ceiling of 1 and 16. Measure it on Android. If
      8 MB is not good there, write the measured limit in
      `docs/not-covered.md`.
- [x] Test the shape with 30 tasks that block: 4 threads before, 16 during,
      14 tasks in the queue, and 4 threads again after the idle time. Use a
      short idle time in the test.
- [x] The pool does not start with zero threads. A class or module of the
      project with an `async def` or an async generator starts it in
      `<clinit>`. `_emit_clinit` in `Py2APK/compiler_j/module.py` returns
      early when there are no static fields, so give it a flag for this
      case. That code starts one thread, and that thread starts the
      others. It never waits, because a wait in `<clinit>` can lock the
      loading of the class. The packaged stdlib does not start the pool:
      `contextlib.nullcontext` has an `async def`, and a normal `with` can
      use it. Tests:
      - After the class loads, and before any async call, 4 pool threads
        are alive. Look again for up to 1 s, because they start in the
        background.
      - A program with no `async def` has no pool thread, also with
        `with contextlib.nullcontext():`.
      - A class that already has static fields keeps their values.
- [x] Help: `Promise.get` on a pool thread takes the task and runs it, if
      it has not started. Each task starts exactly one time. Put the task
      and the flag (`compareAndSet`) on the `Promise`, and put the
      `Promise` in the queue. Do not put the flag on the task: an async
      generator sends the same object for each step, so an old entry in the
      queue would start the next step a second time. Never call
      `queue.remove`, which searches the full queue. See "What the queue
      costs" in facts. A thread that is not from the pool only waits.
- [x] **Each** task in the queue belongs to a `Promise`, so its waiter can
      help. Change all four callers of `submit`: `_emit_async_wrapper`,
      `_async_generator_class` (`__anext__`),
      `_async_generator_aclose_lines` (`aclose`), and `anext_default` in
      `Py2APK/stdlib/py2apk.py`. Run
      `ripwire . --grep='submit(' --grep-in=any` again before the commit. A
      generator step that does not do this locks the pool. This was tested.
- [x] `async for` over one of our async generators runs each step on this
      thread, with no queue. The generator class gets a direct step, and
      the loop uses it when the object has one. All other iterators keep
      `__anext__` and help. The implicit `aclose` after a `break` does the
      same. Test that all steps see one `Thread.currentThread()`.
- [x] An error in a task that nobody can await is not lost. Now the JVM
      prints nothing, and CPython prints the traceback. When a call of an
      `async def` is a statement with no `await`, or the result of
      `create_task` is not used, the compiler marks the `Promise`. When a
      marked task fails, print the traceback to `stderr`, which Android
      sends to logcat. This goal tells the user to start tasks in this way.
      A task that is kept in a name, but never awaited, reports its error
      when the `Promise` is collected. Use a `PhantomReference` with a
      `ReferenceQueue`: `Cleaner` needs API 33. Test it with `System.gc()`
      and a time limit.
- [x] `asyncio.run` on a pool thread raises `RuntimeError`, with the
      message of CPython: `asyncio.run() cannot be called from a running
      event loop`. Now it gives a value.
- [x] Write the deadlock tests before the pool, with a time limit of 20 s
      for each. Use counters, not times. Run each one with a ceiling of 1,
      2, and 16. The number of pool threads is never more than the ceiling:
      - Copies of `foo`, one more than the ceiling. Each one waits for
        `gather` of 10 tasks.
      - 40 tasks that use `async for`, and `anext` with a default.
      - 40 tasks that `break` out of `async for`, 40 that call
        `await g.aclose()`, and 40 that use `aclosing`.
      - A random test: trees of tasks, waits for older tasks, and locks in
        a fixed order. Use fixed seeds.
      - 100 chains of four calls, and `gather` inside `gather`, three
        levels deep.
      - 60 tasks with one `asyncio.Lock`. The holder awaits a new task.
        Do the same with `Semaphore(1)`, `Semaphore(2)`, and
        `BoundedSemaphore(1)`.
      - A task starts with `create_task`, and another task awaits it.
      - An error in a task that a waiter runs goes to the waiter.
      - After 10000 tasks, the pool has 4 to 16 threads (ceiling 16 only).
- [x] Write the three open cases of "What this goal does not solve" in
      `docs/not-covered.md`, with an example of each. Include
      `Semaphore(0)` with 20 waiters, which works before this goal.

## Phase 3 — Verification

- [x] Measure as in facts: one `await` after another, and the threads and
      the time for 1, 5, 10, and 100 chains. Use the ceiling of 16. Use an
      emulator or a phone with `dalvikvm64`. Also measure how long the
      caller needs to start 1 and 100 tasks, and the cost to put one task
      when 0 and 10000 tasks wait. The two must be about the same. Write
      the numbers, and the device, in `evidence.md`. If no device can
      start, write `Android: not run`.
- [x] Run `templates/weather_builtin` on an emulator with a server that
      answers after 10 seconds. The button still reacts, and there is no
      ANR. Then call `asyncio.run` in `onCreate` of a scratch copy, and
      check that the message is clear.
- [x] In `docs/covered.md`, change the `Executors` example in "Thread
      pool, callback, and Runnable". First say to use `async def`, because
      its pool is ready. For a Java pool, show one pool for the app, not
      one for each Activity. Change the same example in `ROADMAP.md`.
- [x] Check each point of "UI thread and thread pool" in `AGENTS.md`
      against the code and against each template. Write one line for each
      point in `evidence.md`, with the test that proves it.
- [x] Update `docs/covered.md`, `docs/not-covered.md`,
      `docs/asyncio-threads.md`, `ROADMAP.md`, and the docstring of
      `Py2APK/stdlib/asyncio.py`. The text `the pool has no thread cap` is
      no longer true. Say how many requests can be open at one time, and
      that the UI thread must start an `async def` without a wait. In `docs/not-covered.md`, repair the
      broken sentence "`asynccontextmanager` and stays rejected". Run
      `ripwire . --doc-drift --legend=dict` until `drift="0"`.
- [x] Run `PYTHONHASHSEED=0 just jasmin-diff`: only async code, `super()`
      calls, and `<clinit>` change. Delete `.py2apk/jasmin-baseline.json`.
- [x] Run `just check`, `just lint`, and `just test` with
      `tests/test_async_await.py`, `tests/test_async_generators.py`,
      `tests/test_async_runtime.py`, `tests/test_templates_compile.py`, and
      `tests/test_pythonic_types.py`. Do not run the full suite. Run
      `ripwire . --quality-delta --format=lines`. Fix all failures.
- [x] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/async-pool/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [x] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 4 — Closure

- [x] Check all completed tasks in `goals/async-pool/plan.md`.
- [x] Run `sila gate` before the commit.
- [x] Commit with `(goals/async-pool/goal.md)` under `perf:`.
- [x] Certify: `sila goals certify async-pool --evidence=goals/async-pool/evidence.md`,
      or `sila goals audit async-pool`.
- [x] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
