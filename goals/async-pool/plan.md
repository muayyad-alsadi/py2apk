# Plan: A fast async pool: ready threads, a ceiling, no deadlock

Read [facts.md](facts.md) first. It has the design in four steps, why it
cannot lock up, and the numbers.

## Phase 1 — `await` on the same thread

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `Promise`, `await`, and `executor`. Record each query and its match
      count. Run `ripwire . --impact=_await_promise` and
      `--impact=_emit_async_wrapper`.
- [ ] Write failing tests in `tests/test_async_await.py`. In a chain of
      four `async def` calls, each call sees the same
      `Thread.currentThread()`. In `gather(a(), b())`, the two run at the
      same time: each waits until the other has started.
- [ ] Record in the index which methods are `async def`, also for other
      modules and for the packaged stdlib. A `def` that returns a
      `Promise` is not one.
- [ ] Write a second method, `m$direct`, for each `async def`. It has the
      same parameters, runs the body on this thread, and gives back the
      value or raises the error.
- [ ] `await m(...)` calls `m$direct` when `m` is a known `async def`.
      Cover a function, a method, `super().m()`, and a call into another
      module. All other cases keep `Promise.get()`.
- [ ] The body never runs on the caller of a normal `def`. Add tests that
      compare thread names: a call with no `await` from a normal `def`,
      and `asyncio.run`. In both, each function of the chain runs on a
      pool thread. `_Run` must not use `m$direct`.
- [ ] A wait on the UI thread raises `RuntimeError`, before it blocks:
      `asyncio.run() would block the UI thread. Call the async function
      without waiting, and use runOnUiThread for the result`. A `Promise`
      that is done gives its result. Test it on the JVM with a small fake
      `android.os.Looper` class. With no such class, nothing changes.
- [ ] Tests for the cases that can go wrong:
      - A subclass replaces `m` with an `async def`, and with a `def` that
        returns a `Promise`.
      - An error goes through three levels, with the same class and the
        same message, and `finally` runs at each level.
      - A result of `int`, `float`, `bool`, `str`, a list, and `None`.
      - `f(await a(), await b())`, and an `await` in a loop with
        `try`/`except`.
      - A chain of 900 levels ends with a result.
- [ ] Add `tests/idioms/await_chain.py`. It prints the same text on the
      JVM and on CPython.
- [ ] A project that an older Py2APK compiled must compile again. Find how
      `cli_compile.py` and the stdlib cache see a new compiler, and add a
      test.
- [ ] Commit this phase by itself under `perf:` with
      `[goal: async-pool]`.

## Phase 2 — The pool

- [ ] First check if the Jasmin pool in `Py2APK/compiler_j/module.py` can
      be Python in `Py2APK/stdlib/py2apk.py`. Choose the shorter one.
- [ ] 4 ready threads, up to 16, then the queue. Build it as in "How to
      build the pool" in facts: a `ThreadPoolExecutor`, a
      `LinkedTransferQueue`, and a handler that puts the refused task in
      the same queue. Do not write a new pool class. The ceiling is hard:
      no code path goes above it. The queue has no limit. Write two named
      constants in one place: `n = 4` ready, and `a * n = 16` at most.
- [ ] Test the shape with 30 tasks that block: 4 threads before, 16 during,
      14 tasks in the queue, and 4 threads again after the idle time. Use a
      short idle time in the test.
- [ ] If `async-with` has landed (or once both land), test `asyncio.Lock`
      under a small pool ceiling: 1 holder that awaits a new task plus
      `ceiling - 1` waiters (and 60 tasks contending on one lock) must
      complete without deadlocking when `__aexit__` runs.
- [ ] The pool does not start with zero threads. A class or module with an
      `async def` starts it in `<clinit>` (`_emit_clinit` in
      `Py2APK/compiler_j/module.py`). That code starts one thread, and
      that thread starts the others. Tests:
      - After the class loads, and before any async call, 4 pool threads
        are alive.
      - A program with no `async def` has no pool thread.
      - A class that already has static fields keeps their values.
- [ ] Help: `Promise.get` on a pool thread takes the task and runs it, if
      it has not started. Each task starts exactly one time: a flag on the
      task (`compareAndSet`), and never `queue.remove`, which searches the
      full queue. See "What the queue costs" in facts. A thread that
      is not from the pool only waits.
- [ ] **Each** task in the queue belongs to a `Promise`, so its waiter can
      help. Change all callers of `submit`: `_emit_async_wrapper` and
      `_async_generator_class` in `Py2APK/compiler_j`, and `anext_default`
      in `Py2APK/stdlib/py2apk.py`. A generator step that does not do this
      locks the pool. This was tested.
- [ ] Write the deadlock tests before the pool, with a time limit of 20 s
      for each. Use counters, not times. Run each one with a ceiling of 1,
      2, and 16. The number of pool threads is never more than the ceiling:
      - Copies of `foo`, one more than the ceiling. Each one waits for
        `gather` of 10 tasks.
      - 40 tasks that use `async for`, and `anext` with a default.
      - A random test: trees of tasks, waits for older tasks, and locks in
        a fixed order. Use fixed seeds.
      - 100 chains of four calls, and `gather` inside `gather`, three
        levels deep.
      - 60 tasks with one lock. The holder awaits a new task.
      - A task starts with `create_task`, and another task awaits it.
      - An error in a task that a waiter runs goes to the waiter.
      - After 10000 tasks, the pool has 4 to 16 threads (ceiling 16 only).
- [ ] Write the two open cases of "What this goal does not solve" in
      `docs/not-covered.md`, with an example of each.

## Phase 3 — Verification

- [ ] Measure as in facts: one `await` after another, and the threads and
      the time for 1, 5, 10, and 100 chains. Use an emulator or a phone
      with `dalvikvm64`. Also measure how long the caller needs to start
      1 and 100 tasks, and the cost to put one task when 0 and 10000 tasks
      wait. The two must be about the same. Write the numbers, and the device, in
      `evidence.md`. If no device can start, write `Android: not run`.
- [ ] Run `templates/weather_builtin` on an emulator with a server that
      answers after 10 seconds. The button still reacts, and there is no
      ANR. Then call `asyncio.run` in `onCreate` of a scratch copy, and
      check that the message is clear.
- [ ] In `docs/covered.md`, change the `Executors` example in "Thread
      pool, callback, and Runnable". First say to use `async def`, because
      its pool is ready. For a Java pool, show one pool for the app, not
      one for each Activity.
- [ ] Check each point of "UI thread and thread pool" in `AGENTS.md`
      against the code and against each template. Write one line for each
      point in `evidence.md`, with the test that proves it.
- [ ] Update `docs/covered.md`, `docs/not-covered.md`, `ROADMAP.md`, and
      the docstring of `Py2APK/stdlib/asyncio.py`. The text
      `the pool has no thread cap` is no longer true. Say how many
      requests can be open at one time, and that the UI thread must start
      an `async def` without a wait. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/async-pool/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 4 — Closure

- [ ] Check all completed tasks in `goals/async-pool/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/async-pool/goal.md)` under `perf:`.
- [ ] Certify: `sila goals certify async-pool --evidence=goals/async-pool/evidence.md`,
      or `sila goals audit async-pool`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
