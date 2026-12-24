# Facts: Compile more async forms: module-level run, captured locks, and kept tasks that fail

## Measured

2026-12-25, commit `7931c01`, JVM and CPython:
- `X: int = asyncio.run(f())` at module level:
  `await is only supported inside async def`. CPython prints `3`.
- `sem = asyncio.Semaphore(1)` in an `async def`, used by a nested
  `async def`: `cannot infer type of captured variable 'sem'`. CPython
  prints `4`.
- `asyncio.create_task(bad())`, and `bad` raises: the JVM prints nothing.
  CPython prints `Task exception was never retrieved` and the traceback to
  `stderr`.

## Constraints

- Module-level `asyncio.run` runs in `<clinit>`. A pool thread that needs
  the same class then waits for the class to load, and the class waits for
  the pool thread: a deadlock. A test must cover a coroutine of the same
  module. If the body needs its own module, run the module-level statement
  outside `<clinit>`, or give a clear compile error for this one case.
- `asyncio.run` on the UI thread raises an error (`async-pool`). An Activity
  module loads on the UI thread, so the message must be clear there.
- The type of a captured variable comes from the constructor call. Use the
  same rule for each class, not only for `asyncio`.
- A kept task reports its error when the `Promise` is collected and nobody
  called `get`. `java.lang.ref.Cleaner` needs API 33, so use a
  `PhantomReference` with a `ReferenceQueue`, and no new thread that keeps
  the app alive. Print to `stderr`.
- Run `touch Py2APK/stdlib` after each edit there.
- No new dependency.

## Git Pin Points
- goal created: `7931c01`
