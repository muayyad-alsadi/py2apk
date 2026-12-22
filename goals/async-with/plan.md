# Plan: Compile async with, and add asyncio.Lock and Semaphore

Read [facts.md](facts.md) first. It has the measured behavior behind
each rule here.

## Decided: real threads, not `java.nio` and not virtual threads

Do not change this in this goal. Our `asyncio` blocks one real thread for
each `async def` call.

- `java.nio.channels.Selector` does not help until compiled code can stop
  at an `await` and continue. Android has no instruction for this, so the
  compiler must make a state machine. That is a large change.
- Virtual threads are not on Android, up to API 36.

The reasons and the numbers are in
[facts.md](facts.md#why-our-asyncio-uses-real-threads).

## Phase 1 — Repair the sync `with`

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `async with`, `Promise`, and cleanup. Record each query and its
      match count. Run `ripwire . --impact=_emit_exit`.
- [ ] Write a failing test for each of the three faults in
      `tests/test_cli_compile_try.py` or `tests/test_try_exits.py`.
      Then repair them:
      - After an error, `exc_type` is not `None`. Give the class of the
        error to an `object` or `Class` parameter. Give the error itself
        to a `Throwable` parameter, because the packaged modules use that
        type. The third argument is the error, because Java has no
        traceback object. Without an error, all three are `None`.
      - A second parameter that cannot hold each `Throwable`, such as
        `Exception | None`, is a compile error. The message says to use
        `BaseException | None`.
      - `-> bool | None` and `-> object` stop the error when the result is
        true. Use `py2apk.truth`.
- [ ] Accept `type[BaseException] | None` as an annotation, as
      `java/lang/Class`. Stop if this needs a change outside the
      annotation reader. In that case, document `object` as the type to
      use, and write the reason in `evidence.md`.
- [ ] Commit this phase by itself under `fix:` with `[goal: async-with]`.

## Phase 2 — `async with`, as a processor

- [ ] Add a processor for `ast.AsyncWith` in
      `Py2APK/compiler_j/passes/async_with.py`, and register it in
      `passes/__init__.py`. It writes the form of
      [facts](facts.md#the-new-form-decided-2026-12-21). Each new node
      gets the line of the `async with`.
      - Outside an `async def`, the error is `async with is only
        supported inside async def`. Add `ctx.function`, the nearest
        function around the node, to the context of `ast-passes`, if
        `closures` did not add it first.
      - Many items: enter from left to right, exit from right to left. If
        a later enter fails, the earlier exits run with that error.
      - The class of the error goes to the first argument, as Phase 1
        decides for the sync `with`. The result of `__aexit__` goes
        through `py2apk.truth`. Without an error, it is ignored.
      - An error in `__aexit__` replaces the first error.
      - A missing `__aenter__` or `__aexit__`, a method that is not async,
        and a wrong number of parameters give the error of the normal
        call check. Test that each error names the method and the line
        of the `async with`. If the class has `__enter__`, add the hint
        `use with` when the processor can see it.
      - The `as` target is any target that an assignment accepts.
- [ ] Add `tests/idioms/async_with.py`. It prints the same text on the JVM
      and on CPython: order, no `as`, many items, nested, an error that
      goes out, an error that is stopped, an error in `__aexit__`, a
      failed enter, `return`, `break`, `continue`, and a name from the
      body that is used after the block.
- [ ] Change the two tests that expect `unsupported statement AsyncWith`.
      Add one table with the compile errors above. `aclosing` must give an
      error that names `aclosing`. Add a JVM test for `yield` in an
      `async with` in an async generator.

## Phase 3 — `asyncio.Lock` and `asyncio.Semaphore`

- [ ] `asyncio.Semaphore(value=1)` and `asyncio.Lock()` on
      `java.util.concurrent.Semaphore`: `async def acquire`, `release`,
      `locked`, and `async with`. Do not use a Java `ReentrantLock`. The
      acquire and the release run on different threads.
      - `Semaphore(-1)` is `ValueError`. `release` of a free `Lock` is
        `RuntimeError`.
      - Add missing catalog rows to `Py2APK/stdlib_cache.py`, and run
        `touch Py2APK/stdlib`.
- [ ] Add to `tests/idioms/async_with.py`: 50 tasks add to one counter
      under a `Lock`, and a `Semaphore(2)` never lets three tasks in. Use
      counters in the test, not times.

## Phase 4 — Verification

- [ ] `docs/asyncio-threads.md` exists. Check that it is still true after
      this goal. Link it from the docstring of `Py2APK/stdlib/asyncio.py`.
- [ ] Update `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`:
      `async with` and the two locks work, and the non-goals from facts
      do not. Run `ripwire . --doc-drift --legend=compact` until
      `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/async-with/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 5 — Closure

- [ ] Check all completed tasks in `goals/async-with/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/async-with/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify async-with --evidence=goals/async-with/evidence.md`,
      or `sila goals audit async-with`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
