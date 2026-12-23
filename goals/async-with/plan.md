# Plan: Compile async with, and add asyncio.Lock, Semaphore, and BoundedSemaphore

Read [facts.md](facts.md) first. Prerequisites `ast-passes`,
`generator-try-except`, and `closures` are complete; start after
`try-loop-local-reset` lands. Commit each phase separately with
`[goal: async-with]`.

## Decided: real threads, not `java.nio` and not virtual threads

Do not change this in this goal. Our `asyncio` blocks one real thread for
each `async def` call. See
[facts.md](facts.md#why-our-asyncio-uses-real-threads).

## Phase 1 — Repair sync `with`, annotations, and `as`-target inference

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `async with`, `Promise`, and cleanup. Record each query and its
      match count. Run `ripwire . --impact=_emit_exit`.
- [ ] Write failing tests in `tests/test_cli_compile_try.py` /
      `tests/test_try_exits.py` and repair `_emit_exit`
      (`Py2APK/compiler_j/exceptions.py:351`):
      - Pass `e.getClass()` to an `object`/`Class` param 0, `e` to a
        `Throwable` param 0, `e` to param 1 and param 2; pass three
        `None` values on normal exit.
      - Validate all three parameter types (param 0 in `{Object, Class,
        Throwable}`, params 1 and 2 in `{Object, Throwable}`) so bad
        annotations raise a compile error naming `BaseException | None`
        instead of JVM `VerifyError`.
      - Handle `-> None` (always falsy), `-> bool`, `-> bool | None`,
        and `-> object` (via `py2apk.truth`). Test both true and false
        values, plus packaged `Throwable` `__exit__` and
        `contextmanager`/`suppress` regressions.
      - Add reverse hint (`use async with`) when sync `with` sees a
        class with only `__aenter__`.
- [ ] Support `type[BaseException] | None` (and bare `type | None`) as
      `java/lang/Class` in **both** annotation readers:
      `Py2APK/compiler_j/base.py:726` (`_named_subscript_annotation`)
      and `Py2APK/compiler_j/indexer.py:841` (`_named_subscript_type`),
      with a cross-module import test.
- [ ] Fix `Py2APK/compiler_j/infer.py:555` so a `with`/`async with` `as`
      target gets the `__enter__`/`__aenter__` return type (or stays
      unknown) instead of the manager's type.
- [ ] Commit Phase 1 under `fix:` with `[goal: async-with]`.

## Phase 2 — `async with` processor and two writer intrinsics

- [ ] Add two tiny writer intrinsics (shared rule with `_emit_exit`):
      one for void-safe exit truthiness (`-> None` is `False`, else
      `py2apk.truth`) and one for the first exit argument (`e.getClass()`
      for `Object`/`Class`, `e` for `Throwable`), plus a clear error
      naming `__aenter__`/`__aexit__` and the `async with` line (with
      `use with` hint when the writer sees `__enter__`).
- [ ] Add `ast.AsyncWith` processor in
      `Py2APK/compiler_j/passes/statements.py` and register it in
      `passes/__init__.py` **before** `closures_nested` and
      `function_facts`. Use existing `ctx.in_async_function` (do NOT add
      `ctx.function`). Outside an `async def`, raise `async with is only
      supported inside async def`.
      - Lower one or more items using the form in `facts.md` with
        `target = $entered` **inside** `try` and all temps from
        `ctx.new_name` (`$mgr`, `$entered`, `$ok`, `$exc`).
      - Verify Java `Throwable` behavior in `except BaseException` (use
        `Throwable` if needed, or document the difference).
- [ ] Add `tests/idioms/async_with.py` covering: order, no `as`,
      attribute/subscript/tuple targets (including failed tuple unpack
      still calling `__aexit__`), many items, nested, `-> None` /
      `-> bool` / `-> bool | None` / `-> object` exits, error going out,
      error stopped, error in `__aexit__`, failed `__aenter__`, `return`
      (including last stmt of `-> int`), `break`, `continue`, loop-carried
      local, nested `def` / `nonlocal x` in `async with ... as x`, body
      using user names `ok`/`mgr`/`e`, and `yield` in `async with` in an
      async generator.
- [ ] Update `tests/test_async_await.py:265` and
      `tests/test_async_generators.py:343`. Add compile-error table
      (missing `__aenter__`/`__aexit__`, non-async, wrong arity,
      `__aexit__(self, *args)` until `call-forms`, `aclosing`, and
      `asynccontextmanager`) and add positive, negative, idempotence,
      and registration-order tests in `tests/test_ast_passes.py`.
- [ ] Commit Phase 2 under `feat:` with `[goal: async-with]`.

## Phase 3 — `asyncio.Lock`, `Semaphore`, `BoundedSemaphore`, and async `nullcontext`

- [ ] Add `availablePermits() -> int`, `tryAcquire() -> bool`, and the
      fair `Semaphore(int, boolean)` constructor to
      `ty-stubs/java/util/concurrent/__init__.pyi`,
      `Py2APK/stdlib_cache.py`, and `tests/_compile_helpers.py`.
- [ ] Implement in `Py2APK/stdlib/asyncio.py` (using fair
      `Semaphore(n, True)` and `acquireUninterruptibly()`):
      - `asyncio.Semaphore(value=1)`: `async def acquire() -> bool`
        (returns `True`), `release()`, `locked() -> bool`, `__aenter__`
        (returns `None`), `__aexit__`; `Semaphore(-1)` raises
        `ValueError`; `Semaphore(0)` starts locked.
      - `asyncio.BoundedSemaphore(value=1)`: raises `ValueError` on
        over-release.
      - `asyncio.Lock()`: atomic guard (e.g. `AtomicBoolean`) so
        concurrent double-release raises `RuntimeError` without ever
        raising permits above 1.
- [ ] Add `async def __aenter__` and `__aexit__` to
      `contextlib.nullcontext` in `Py2APK/stdlib/contextlib.py`. Run
      `touch Py2APK/stdlib`.
- [ ] Add concurrency & cleanup tests to `tests/idioms/async_with.py`:
      20 tasks incrementing a counter under `Lock` with
      `await asyncio.sleep(0)` between read and write (verify removing
      the lock fails the test), `Semaphore(2)` max-2 gate with
      `await asyncio.sleep(0)`, `BoundedSemaphore` over-release
      `ValueError`, `Lock` double-release `RuntimeError`, exception /
      `return` / `break` / `continue` releasing `Lock`/`Semaphore`, and
      `async with nullcontext(...)`.
- [ ] Commit Phase 3 under `feat:` with `[goal: async-with]`.

## Phase 4 — Verification

- [ ] Check `docs/asyncio-threads.md` is still accurate and link it from
      `Py2APK/stdlib/asyncio.py`.
- [ ] Update `docs/ast-passes.md`, `docs/covered.md`,
      `docs/not-covered.md`, and `ROADMAP.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time
      (confirm runtime stays under 5 minutes), and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record a `sila case` / `lesson` (including the thread cost of
      `async with lock` for `async-pool`). Run `sila facts verify`, and
      write `goals/async-with/evidence.md` with `Verdict: PASS` on its
      own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 5 — Closure

- [ ] Check all completed tasks in `goals/async-with/plan.md`.
- [ ] Run `sila gate` before the final commit.
- [ ] Certify: `sila goals certify async-with --evidence=goals/async-with/evidence.md`,
      or `sila goals audit async-with`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
