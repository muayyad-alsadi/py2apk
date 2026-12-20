# Plan: `await` gives its thread back

**Very challenging.** Read [facts.md](facts.md) first, and "What is hard"
in it. Start when `async-pool` and `generator-try-except` are done. Commit
each phase by itself.

## Phase 1 — Test the hard parts first

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `await`, `generator`, and `state machine`. Record each query and its
      match count. Run `ripwire . --impact=_emit_yield` and
      `--impact=_await_promise`.
- [ ] Write one Jasmin class by hand with an `await` in `try`/`finally`,
      one in `except`, and one in `f(await a(), await b())`. Run it on the
      JVM and on Android. If this does not work, stop, and write the reason
      in `docs/asyncio-threads.md`.

## Phase 2 — The compiler and the runtime

- [ ] `Promise.then`, and a `complete` that puts the waiters in the queue.
- [ ] `await` as a pause. Share the code for saved locals and the jump
      table with the generators. Cover an assignment, an expression, a
      call with two waits, a loop, a condition, `try`, `with`, `return`,
      and `gather`.
- [ ] `async for`, `anext`, and an `await` in an async generator.
- [ ] `asyncio.sleep` on one timer thread. If `asyncio.Lock` and
      `Semaphore` exist, they keep a list of waiters and block no thread.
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
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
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
