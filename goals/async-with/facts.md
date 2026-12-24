# Facts: Compile async with, and add asyncio.Lock, Semaphore, and BoundedSemaphore

Measured on 2026-12-20 and re-verified on 2026-12-23 at commit `134f22e`
with OpenJDK 25.0.5.1 (30 hand-lowered JVM probes against CPython). No
probe ran on an Android device.

## Measured

- `async with` is refused now: `unsupported statement AsyncWith`
  (`tests/test_async_await.py:265`, `tests/test_async_generators.py:343`,
  also for `aclosing`).
- Sync `with` has three faults in `_emit_exit`
  (`Py2APK/compiler_j/exceptions.py:351`):
  - `exc_type` is always `None`, also after an error.
  - `exc: Exception | None` compiles, then fails at start with
    `VerifyError`. `BaseException | None` and `object` work.
  - `-> bool | None` returning `True` does not stop the error; only
    `-> bool` does.
- Annotation readers: `type[BaseException] | None` (and bare `type | None`)
  fails in both `_named_subscript_type` (`indexer.py:841`) and
  `_named_subscript_annotation` (`base.py:805`). Importing
  `types.TracebackType` fails in the host `functools.py`.
- Pass 1 (`infer.py:555`) wrongly gives a `with`/`async with` `as` target
  the manager's type (`String; does not match LMain/M;` on untyped
  `return t`).
- Hand-lowered `try`/`except`/`finally` + `await` probes:
  - **Works already:** `return`, `continue`, `break`, stopped errors,
    error in `__aexit__`, nested managers, `yield` in an async generator,
    and falsy `object` / `bool | None` results.
  - **Fails today without intrinsics:**
    - `__aexit__ -> None` fails with `a condition needs a value`.
    - `py2apk.truth(x)` fails with `unknown local 'py2apk'` unless
      imported.
    - `<class of e>` has no working Python source form (`type(e)` and
      `e.__class__` are refused; `e.getClass()` works for `object` but
      not for `Throwable` and is missing from the test catalog).
    - Missing `__aenter__` or wrong exit signature gives generic
      `unsupported expression Call` without naming the method.
  - **Fails in loops until `try-loop-local-reset`:** a local born in the
    block resets to `0`/`null` on the next loop pass (`JVM: x 0`,
    `CPython: x 5`).
  - **CPython target-binding rule:** when `async with M() as (a, b):`
    fails to unpack, CPython STILL calls `__aexit__` with `TypeError`.
    Target binding must sit *inside* `try`, while `__aenter__()` stays
    outside `try`.
- `java.util.concurrent.Semaphore(n, True)` (fair FIFO, matching CPython)
  compiles and runs on OpenJDK. `ty-stubs/java/util/concurrent/__init__.pyi:36`
  currently lacks `availablePermits()`, `tryAcquire()`, and the 2-arg
  fair constructor, and `tests/_compile_helpers.py` also needs their
  catalog rows (it already has `AtomicBoolean` rows).

## Current State

- `ast-passes`, `generator-try-except`, `typed-rewrites`, `writer-scans`,
  and `closures` are all implemented.
- `Ctx` (`Py2APK/compiler_j/passes/__init__.py:36`) already provides
  `ctx.in_async_function`, `ctx.enclosing_function`, and `ctx.ensure_import`.
- `_walk_assignments` now lives in `Py2APK/compiler_j/passes/facts.py:315`,
  and `closures.py:633` already handles `ast.AsyncWith`.
- `_open_region`, `_close_region`, and `_leaving` in
  `Py2APK/compiler_j/exceptions.py` are used by the sync `with` writer
  (the `async with` processor lowers to `try`/`except`/`finally`).
- `asyncio` has no `Lock`, `Semaphore`, or `BoundedSemaphore` now.
- `contextlib.nullcontext` (`Py2APK/stdlib/contextlib.py:29`) has sync
  `__enter__`/`__exit__`, not async `__aenter__`/`__aexit__`.
- `Py2APK/stdlib/asyncio.py` needs no new file in `pyproject.toml`.

## The new form (revised 2026-12-23)

`async with` is a processor in `Py2APK/compiler_j/passes/statements.py`
(registered before `closures_nested` and `function_facts`). It writes
the full PEP 343 form with `await`, keeping `target = $entered` inside
`try` and using two tiny writer intrinsics so `-> None` exits and
`Class`/`Throwable` first arguments work without hiding `await` from
`async-suspend`:

```python
$mgr = EXPR
$entered = await $mgr.__aenter__()
$ok = True
try:
    target = $entered
    BLOCK
except BaseException as $exc:
    $ok = False
    if not $exit_true(await $mgr.__aexit__($exc_arg($exc), $exc, $exc)):
        raise
finally:
    if $ok:
        await $mgr.__aexit__(None, None, None)
```

- `$mgr`, `$entered`, `$ok`, and `$exc` all come from `ctx.new_name`.
- `$exit_true(expr)` treats a `void` (`-> None`) result as `False`, and
  evaluates non-void results with `py2apk.truth`.
- `$exc_arg(e)` passes `e.getClass()` for `Object`/`Class` parameters
  and `e` for `Throwable` parameters (sharing the rule with `_emit_exit`).
- `finally` runs the exit for `return`, `break`, and `continue`.
- Many items: nest one form inside the other, left to right.
- `await` in `finally` blocks a thread now; `async-suspend` depends on
  `async-with` to add `yield` in `finally` for this form.

## Why our asyncio uses real threads

The full record, with the numbers and four options, is in
[the facts of `aiohttp-client`](../aiohttp-client/facts.md#why-our-asyncio-uses-real-threads).
In short:

- **It is not a real asyncio.** Each `async def` call takes one operating
  system thread, and `await` blocks the thread of the caller.
- **Not `java.nio.channels.Selector` or virtual threads:** Android lacks
  virtual threads up to API 36, and `Selector` needs a coroutine state
  machine (`async-suspend`).
- **Pool ceiling interaction:** `__aexit__` is an `async def`, so it
  needs a pool thread while running. Coordinate with `async-pool` (which
  adds the ceiling deadlock test with `Lock`).

## Constraints

- All Java calls exist since Android API 1.
- `with` in existing programs keeps its result, except for the repaired
  faults. Packaged modules using `Throwable` for `__exit__` must still
  compile.
- Do not add a dependency.
- Run `touch Py2APK/stdlib` after each edit there.
- `async-pool` (Seq #21) shares `Py2APK/stdlib/asyncio.py`,
  `docs/covered.md`, `docs/not-covered.md`, `ROADMAP.md`, and the single
  stdlib cache `~/.cache/py2apk/stdlib_j/`. Do not run both suites at
  the same time.

## Non-Goals

Write these in `docs/not-covered.md`:

- `asynccontextmanager` and `aclosing` (tracked in `async-generator-close`,
  which depends on `generator-close`). They stay compile errors.
- `asyncio.Event`, `Queue`, `Condition`, `TaskGroup`, `wait_for`, and
  `task.cancel()`.
- `__aexit__(self, *args)` (waits for `call-forms`).
- `asyncio.Semaphore` limits the tasks in the block, not the threads.
- A traceback object (Java has none).
- `asyncio.TimeoutError` (`aiohttp-client` adds it).

Good next goal: `asynccontextmanager`.

## Git Pin Points
- goal created: `a84d388`
- goal first verification passed: `967b0f7`
- goal last verification passed: `967b0f7`
