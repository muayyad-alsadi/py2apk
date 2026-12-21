# Facts: Compile async with, and add asyncio.Lock and Semaphore

Each fact in "Measured" comes from a compile probe on 2026-12-20, with
OpenJDK 25.0.5.1. No probe ran on an Android device.

## Measured

- `async with` is refused now: `unsupported statement AsyncWith`. Tests
  in `tests/test_async_await.py` and `tests/test_async_generators.py`
  expect this text, also for `aclosing`.
- The sync `with` has three faults in `_emit_exit`
  (`Py2APK/compiler_j/exceptions.py`):
  - `exc_type` is always `None`, also after an error. So
    `if exc_type is not None` is wrong, with no message.
  - `exc: Exception | None` compiles, and then the program stops at start
    with `VerifyError`. `BaseException | None` and `object` work.
  - `-> bool | None` that returns `True` does not stop the error. Only
    `-> bool` does.
- The usual signature does not compile: `type[BaseException] | None` is
  `unsupported annotation Subscript`, and an import of
  `types.TracebackType` fails in the host `functools.py`.
- An `async def __aenter__` and an `async def __aexit__` compile now, and
  a direct call with `await` works. Only the statement is missing.
- `yield` in a sync `with` works in an async generator, with one exit.
- `java.util.concurrent.Semaphore` works as a class field, and an
  `async def acquire` can wait on it.

## Current State

- `async def` starts at the call, on a thread of a pool with no limit.
  `await` blocks its thread in `Promise.get()`, which raises the first
  error again. So a wait inside a wait cannot lock the pool.
- `ast.AsyncFor` shows where a new async statement goes:
  `_AsyncMixin.STMT_HANDLERS`, `_RUNTIME_NODES` in
  `Py2APK/cli_compile.py`, `_walk_assignments` in
  `Py2APK/compiler_j/lambdas.py`, and `_yield_in_loop` in
  `Py2APK/compiler_j/generators.py`.
- `_open_region`, `_close_region`, and `_leaving` in
  `Py2APK/compiler_j/exceptions.py` run the cleanup on each way out.
  They take any cleanup function, so `async with` can use them.
- `asyncio` has no `Lock` and no `Semaphore` now.
- `Py2APK/stdlib/asyncio.py` needs no new file in `pyproject.toml`.

## The new form (decided 2026-12-21)

`async with` becomes a processor of `ast-passes`. The compiler never sees
`ast.AsyncWith`, so the four places above need no change. The processor
writes the full form of PEP 343, with `await`:

```python
mgr = EXPR
target = await mgr.__aenter__()
ok = True
try:
    BLOCK
except BaseException as e:
    ok = False
    if not py2apk.truth(await mgr.__aexit__(<class of e>, e, e)):
        raise
finally:
    if ok:
        await mgr.__aexit__(None, None, None)
```

- `finally` runs the exit for `return`, `break`, and `continue`. The
  short form in PEP 492 uses `else`, which these skip. Do not use it.
- `mgr` and `ok` come from `ctx.new_name`.
- Many items: one form in the other, from left to right.
- The sync `with` does not share this code now. The three faults of
  `_emit_exit` do not go into `async with`. The same test table checks
  both forms.
- `await` in `finally` blocks a thread now, which is correct. For
  `async-suspend`, it is a `yield` in `finally`. That goal must add it.

## Why our asyncio uses real threads

The full record, with the numbers and four options, is in
[the facts of `aiohttp-client`](../aiohttp-client/facts.md#why-our-asyncio-uses-real-threads).
In short:

- **It is not a real asyncio.** Each `async def` call takes one operating
  system thread, and `await` blocks the thread of the caller. In a test
  on OpenJDK, 100 HTTP requests used 428 threads. 302 of them waited in
  `Promise.get()`, and 100 waited for the network.
- **Not `java.nio.channels.Selector`:** Android has it since API 1. But a
  loop must continue an `async def` at the line where it stopped, and our
  compiled code cannot do that. `Selector` alone removes only the 100
  threads that wait for the network.
- **Not virtual threads:** they fit best. The same test used 33 threads,
  with only the pool replaced. But Android up to API 36 does not have
  them.
- **The way out later:** generators already stop and continue, with
  `$state` and saved locals in `Py2APK/compiler_j/generators.py`. A real
  `await` can use the same method.

For `async with`, this means:

- The cleanup code can wait for `__aexit__` in place, because `await` only
  blocks. With a real event loop, `__aexit__` is also a stop point, and it
  is inside an error handler. So use the existing `await` code for it.
  Then a later change of `await` needs no change here.
- `Lock` and `Semaphore` block a thread. An event loop needs a queue of
  waiting tasks instead. The public names stay the same.

## Constraints

- All Java calls exist since Android API 1.
- `with` in existing programs keeps its result, except for the three
  faults. The packaged modules use `Throwable` for the parameters of
  `__exit__`, and they must still compile.
- Do not add a dependency.
- Run `touch Py2APK/stdlib` after each edit there.
- `requests-client` can run at the same time, in another worktree. These
  files are shared: `Py2APK/stdlib_cache.py` (new rows only),
  `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`. Edit the
  docs and make the commits one after the other. All worktrees use one
  cache, `~/.cache/py2apk/stdlib_j/`, so do not run both test suites at
  the same time.

## Non-Goals

Write these in `docs/not-covered.md`:

- `asynccontextmanager` and `aclosing`. They stay compile errors.
- `asyncio.Event`, `Queue`, `Condition`, `BoundedSemaphore`,
  `TaskGroup`, `wait_for`, and `task.cancel()`.
- `asyncio.Semaphore` limits the tasks in the block, not the threads. Each
  waiting task still has a thread.
- A traceback object. Java has none.
- `asyncio.TimeoutError`. `aiohttp-client` adds it.

Good next goal: `asynccontextmanager`.

## Git Pin Points
- goal created: `a84d388`
