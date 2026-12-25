# Plan: `await` gives its thread back

**Challenging.** Read [facts.md](facts.md) first. It has the design. Start
when `aiohttp-client` is done. All other goals that this one needs are
done. Commit each phase by itself.

## Phase 1 — Prove the hard parts first

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `await`, `generator`, and `state machine`. Record each query and its
      match count. Run `ripwire . --impact=` for `_await_promise`,
      `_emit_async_wrapper`, `_emit_async_direct`,
      `_compile_generator_body`, `_try_statement`, and
      `_async_for_statement`. Run `PYTHONHASHSEED=0 just jasmin-snapshot`.
- [ ] Measure before the first change, on the JVM and on the emulator: one
      `await` of a small function, and a chain of four. Write the numbers in
      `evidence.md`.
- [ ] Allow a pause in `finally` in the generators. Make a resume label at
      each pause that is written, and not at each `yield` in the source.
      Write the `lookupswitch` after the body, when all labels are known. A
      pause must not run the `finally`. Test a normal end, an error,
      `return v`, `break`, and `continue`, each with a `yield` in
      `finally`. The held value of `return` must survive.
- [ ] By hand, in Python that the generators compile: a driver with
      `return` in `try`/`finally`, a pause in `except`, and the two threads
      of the race in facts. Run it on the JVM and on the emulator with API
      35 and API 23. Stop the goal only for a `VerifyError` that cannot be
      repaired. Then write the reason in `docs/asyncio-threads.md`, and
      tell the user.

## Phase 2 — The compiler and the runtime

- [ ] `Promise.then`, and a `complete` that puts the waiters in the queue.
- [ ] `$enter` in place of `$direct`, for each `async def`, with the bridge
      for a normal `def`. The driver, `$done`, and the saved result. Test a
      base with no `await` and a subclass that pauses, and the reverse, at a
      ceiling of 1.
- [ ] The processor, in `Py2APK/compiler_j/passes/await_suspend.py`. Register
      it after `async_with` and `chained_assign`, and before
      `closures_nested`. `function_facts` must stay last. It walks its own
      function one time, and needs no change of the framework. Add it to
      `docs/ast-passes.md` and `tests/test_ast_passes.py`.
- [ ] `_Suspend` in the writer, for `$enter`, `Promise`, `__await__`,
      `gather(a, b)`, `gather(*items)`, and a Java `Future`, which blocks.
- [ ] Cover each form: an assignment, a call with two waits, `and`, `or`, a
      ternary, a chained comparison (each value is read one time), an
      f-string, `assert`, `match`, a subscript, `x += await f()`, an `if`
      and a `while` test with `else`, a list, set, and dict comprehension
      with its `if`, `try`, `except`, `finally`, `return` in `finally`,
      `async with`, a nested `async def`, and `super()`.
- [ ] Async generators: `await` next to `yield`, `async for` with `break`,
      `anext` with and without a default, `aclose`, and `aclosing`. No
      step blocks a thread. A class with its own `__anext__` that waits and
      then ends works.
- [ ] `asyncio.sleep` on one timer thread for the app. `sleep(0)` gives
      others a turn. `sleep(delay, result)` gives back `result`.
- [ ] `Lock`, `Semaphore`, and `BoundedSemaphore` keep a fair list of
      waiters and block no thread. `BoundedSemaphore.release` checks and
      releases in one step. Now two threads can both pass the check.
- [ ] `Promise.get()` in a normal `def`: blocking mode, as in facts.
      `_AnextDefaultTask` and `aclose_object` in `Py2APK/stdlib/py2apk.py`
      use `then` where a task calls them.
- [ ] `await` inside a `with` on a `java.util.concurrent.locks.Lock` is a
      compile error that names `asyncio.Lock`.

## Phase 3 — What the pause makes possible

- [ ] `Event`, `Condition`, and `Queue` (`maxsize`, `put`, `get`,
      `put_nowait`, `get_nowait`, `join`, `task_done`, `QueueEmpty`,
      `QueueFull`), on the same list of waiters.
- [ ] The task object: `cancel()`, `cancelled()`, `done()`, `result()`,
      `exception()`, `add_done_callback(f)`, and the name `asyncio.Task[T]`.
      `CancelledError` and `shield`. `finally` runs one time. A cancelled
      wait for a `Lock`, a `Semaphore`, or a `Queue` loses no permit and no
      item.
- [ ] `wait_for(awaitable, timeout)` and `async with timeout(delay)`, with
      `TimeoutError`. A task that ends at the same moment gives one result,
      never both.
- [ ] `TaskGroup` and `ExceptionGroup` with `message` and `exceptions`. An
      error in one task cancels the others.
- [ ] `to_thread(f, *args)` and the I/O pool of facts. The warm-up rules of
      `AGENTS.md` apply. Move the stream reads, `drain`, and the connection
      in `Py2APK/stdlib/asyncio.py`, and `_exchange` in
      `Py2APK/stdlib/aiohttp.py`, to it. A cancel closes the connection.
      `total` of `ClientTimeout` now also stops a read that blocks. Add
      `readexactly` and `readuntil` to the streams.

## Phase 4 — A long loop gives others a turn

- [ ] Measure the cost: a loop of 100 million short turns, without the
      check and with each option for the clock, on the JVM and on the
      emulator. Use the fastest option.
- [ ] Add the check to `for` and `while` in an `async def`, but not inside
      a normal `with`. Test with a ceiling of 1:
      - A short task is done while a loop of 2 s without `await` runs.
      - `while not done: pass` ends, because another task sets `done`.
      - A loop inside `with lock:` does not pause.
      - A loop in `try`/`finally` runs its `finally` one time.
- [ ] If the fastest option makes the loop more than 5% slower, do not
      ship the check. Write the numbers and `Decided: no` in
      `docs/asyncio-threads.md`, with `await asyncio.sleep(0)` as the way to
      do it by hand.

## Phase 5 — Verification

- [ ] Run each test with a ceiling of 1, 2, and 16. The number of pool
      threads is never more than the ceiling:
      - All deadlock tests of `async-pool`.
      - 100 tasks wait for a signal that the last task sends. 20 tasks wait
        for `Semaphore(0)`. Another task releases a `Lock`.
      - A short task behind 100 tasks with
        `while True: await asyncio.sleep(60)`.
      - 10000 tasks wait at the same time.
      - A normal `def` that calls `Promise.get()` for a task that pauses.
      - A random test with fixed seeds: the awaited task is done before,
        during, and after the pause, and a cancel comes at each of these
        moments. Run it many times.
- [ ] `tests/test_aiohttp.py` passes with no change of its programs. 100
      requests to a server that answers only when 60 are open: this needs
      the I/O pool.
- [ ] Add `tests/idioms/await_suspend.py` and
      `tests/idioms/asyncio_tasks.py`. They print the same text on the JVM
      and on CPython.
- [ ] Measure again as in Phase 1, on the same emulator. One `await` of a
      small function is not slower. Also measure memory and threads with
      10000 waiting tasks. Write `Android: not run` only with the error text
      of the emulator.
- [ ] Update `docs/asyncio-threads.md`, `docs/covered.md`,
      `docs/not-covered.md`, and `ROADMAP.md`. The first two stall cases go
      away. The Java `Future` and the `Promise.get()` case of facts stay.
      Run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, `just jasmin-diff`, `just test` with
      `tests/test_pythonic_types.py`, `tests/test_templates_compile.py`,
      and each test file of this goal, and
      `ripwire . --quality-delta --format=lines`. Do not run the full
      suite. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/async-suspend/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 6 — Closure

- [ ] Check all completed tasks in `goals/async-suspend/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/async-suspend/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify async-suspend --evidence=goals/async-suspend/evidence.md`,
      or `sila goals audit async-suspend`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
