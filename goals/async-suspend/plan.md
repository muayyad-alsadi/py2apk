# Plan: `await` gives its thread back

**Challenging.** Read [facts.md](facts.md) first, and "What is hard" in
it. Start when `async-pool`, `ast-passes`, and `generator-try-except` are
done. Commit each phase by itself.

## Phase 1 — Test the hard parts first

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `await`, `generator`, and `state machine`. Record each query and its
      match count. Run `ripwire . --impact=_emit_yield` and
      `--impact=_await_promise`, and `--impact=_emit_async_wrapper`.
- [ ] Write the output of the processor by hand, in Python: an `await` in
      `try`/`finally`, one in `except`, one in `finally`, one in
      `async with`, and one in `f(await a(), await b())`. Compile it with
      the compiler of today, and run it on the JVM and on Android. Write
      no Jasmin by hand. If `yield` in `finally` cannot work, stop, and
      write the reason in `docs/asyncio-threads.md`.

## Phase 2 — The compiler and the runtime

- [ ] `Promise.then`, and a `complete` that puts the waiters in the queue.
- [ ] Add `ctx.before(stmt)` to `Py2APK/compiler_j/passes/__init__.py`
      with an explicit unconditional-position guard (`ctx.can_hold` is
      `False` inside `BoolOp` RHS, `IfExp`, `While.test`,
      comprehensions, and lambdas) and deterministic insertion order.
- [ ] Add the processor `await_to_generator` in
      `Py2APK/compiler_j/passes/await_suspend.py`, and register it last in
      `passes/__init__.py`. Its check: an `async def` with an `await`. It
      writes the form of [facts](facts.md#the-ast-processor). The
      generators make the state machine; write no second one.
- [ ] Allow `yield` in `finally` in the generators. A pause must not run
      the `finally`.
- [ ] Cover an assignment, an expression, a call with two waits, `and`,
      `or`, a loop, a condition, `try`, `finally`, `async with`, `return`,
      and `gather`.
- [ ] `async for`, `anext`, and an `await` in an async generator.
- [ ] `asyncio.sleep` on one timer thread. `asyncio.Lock`, `Semaphore`,
      and `BoundedSemaphore` keep a list of waiters and block no thread.
      Test 20 tasks that wait for `Semaphore(0)`, and a `Lock` that another
      task releases, with a ceiling of 1. Then remove this case from
      `docs/not-covered.md`.
- [ ] Remove "a waiter helps" from `async-pool` if no code needs it.

## Phase 3 — Optional: a long loop gives others a turn

Start this only when Phase 2 works. Read "Optional" in
[facts.md](facts.md). If you do not build it, write the reason in
`evidence.md`, and then check both tasks.

- [ ] Measure the cost first: a loop of 100 million short turns, without
      the check and with each option for the clock. If the best option
      makes the loop more than 5% slower, stop here.
- [ ] Add the check to `for` and `while` in an `async def`, but not inside
      a normal `with`. Test with a ceiling of 1:
      - A short task is done while a loop of 2 s without `await` runs.
      - `while not done: pass` ends, because another task sets `done`.
      - A loop inside `with lock:` does not pause.
      - A loop in `try`/`finally` runs its `finally` one time.

## Phase 4 — Verification

- [ ] Run each test with a ceiling of 1, 2, and 16. The number of pool
      threads is never more than the ceiling:
      - All deadlock tests of `async-pool`.
      - 100 tasks wait for a signal that the last task sends.
      - A short task behind 100 tasks with
        `while True: await asyncio.sleep(60)`.
      - 10000 tasks wait at the same time.
      - A random test with fixed seeds: the awaited task is done before,
        during, and after the pause. Run it many times.
- [ ] Add `tests/idioms/await_suspend.py`. It prints the same text on the
      JVM and on CPython.
- [ ] Measure on an emulator or a phone: one `await` of a small function,
      and memory and threads with 10000 waiting tasks. Write the numbers in
      `evidence.md`. If no device can start, write `Android: not run`.
- [ ] Update `docs/asyncio-threads.md`, `docs/covered.md`,
      `docs/not-covered.md`, and `ROADMAP.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, `just test` with
      `tests/test_pythonic_types.py` and each test file of this goal, and
      `ripwire . --quality-delta --format=lines`. Do not run the full
      suite. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/async-suspend/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 5 — Closure

- [ ] Check all completed tasks in `goals/async-suspend/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/async-suspend/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify async-suspend --evidence=goals/async-suspend/evidence.md`,
      or `sila goals audit async-suspend`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
