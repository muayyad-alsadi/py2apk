# Plan: Add Promise and shared executor runtime

Design constraints are fixed in [`facts.md`](facts.md). This goal adds
runtime support only; `async def` and `await` lowering belong to
`async-await-trivial`.

## Phase 1 — Runtime contract, intrinsic, and catalog

- [x] Run `sila prime` and `sila recall "Promise async executor"`. Claim
      the goal. Run `ripwire . --impact=SYM --legend=compact` for each
      existing function to edit (`_runtime_catalog`, `_compile_method`,
      `_needs_runtime`, `_emit_expected_argument`, `_types_match`).
- [x] Add the required API-1 Java classes, interface rows, and method
      descriptors (`Object`, `Thread`, `Runnable`, `ThreadFactory`,
      `Executor`, `ExecutorService`, `Future`, `Executors`, `Semaphore`,
      `AtomicBoolean`) and `_RUNTIME_INTERFACES` (`ExecutorService` ->
      `Executor`) to `Py2APK/stdlib_cache.py`, and insert the interface
      rows in `_runtime_catalog`.
- [x] Add `ty-stubs/java/util/concurrent/__init__.pyi`,
      `ty-stubs/java/util/concurrent/atomic.pyi`, and needed entries in
      `ty-stubs/java/lang.pyi` so `just check` passes. Do not create a
      `concurrent.pyi` beside the `concurrent/` directory.
- [x] Add the `py2apk.executor()` intrinsic in `Py2APK/compiler_j/module.py`
      (mirroring `_compile_chr_intrinsic`) that emits `py2apk$DaemonFactory`
      (`newThread` returns a daemon `Thread`), `py2apk$ExecutorHolder`
      (`<clinit>` calls `Executors.newCachedThreadPool`), and the raw
      `.interface public abstract` classes `py2apk/AsyncIterator` and
      `py2apk/AsyncIterable` into `extra_classes`. Quote synthetic field
      names with `json.dumps`.
- [x] Define `Promise` (`__init__` initializes every field, `complete`,
      `fail`, `get`, `is_done` with `settled.get()`), module helpers
      `resolved` and `rejected`, `executor`, and `submit` in
      `Py2APK/stdlib/py2apk.py` using `Semaphore(0)` and
      `AtomicBoolean(False)` (no `CountDownLatch.await` and no
      `Promise.resolved` static method).
- [x] Box primitive call arguments for `java.lang.Object` parameters in
      `Py2APK/compiler_j/base.py` and `Py2APK/compiler_j/calls.py`
      (`_types_match`, overload selection, and `_emit_expected_argument`)
      using `_BOX_METHODS` and `_box`, so `Promise.complete(1)` and
      `resolved(1)` compile from Python source.
- [x] Update `Py2APK/cli_compile.py` `_needs_runtime` so sources containing
      `ast.AsyncFunctionDef`, `ast.Await`, or `ast.AsyncFor` pull in the
      `py2apk` helper.
- [x] Run `touch Py2APK/stdlib`.

## Phase 2 — Proof in `tests/test_async_runtime.py`

- [x] Extend `tests/_compile_helpers.py` catalog helpers with shared
      class and interface rows (including concurrent, Runnable,
      Future/FutureTask, and base `Object`/`Throwable`/`Exception` rows)
      and runtime method signatures without breaking existing tests.
- [x] Add table-driven compile tests for `ensure_stdlib_jasmin()`,
      `py2apk.j.list` entries (`Promise.j`, `AsyncIterator.j`,
      `AsyncIterable.j`, `py2apk$ExecutorHolder.j`,
      `py2apk$DaemonFactory.j`, plus `py2apk.j` and `Error.j`),
      `.interface public abstract py2apk/AsyncIterator` and
      `.interface public abstract py2apk/AsyncIterable`,
      `_runtime_catalog` classes, interface relations,
      and method descriptors, primitive-to-Object boxing, and
      `_needs_runtime` detection (positive and negative cases).
- [x] Add a JVM round-trip test with `java -Xverify:all` (with a tight
      timeout to prove daemon threads do not hang exit) covering:
      `Promise` values (`None`, boxed primitive through
      `complete(1)`/`resolved(1)`, reference), multiple concurrent
      `get()` callers, double-settlement idempotency in both orders,
      `fail()` throwable propagation, `resolved()`/`rejected()`,
      `is_done()` before and after settlement, and executor singleton
      reuse. Assert Jasmin assembly writes empty stderr.
- [x] Add a nested-await test (task A submits and awaits task B) to prove
      the multi-worker pool does not deadlock.
- [x] Run `python3 -m unittest tests.test_async_runtime -v`,
      `just check`, `just lint`, and the full unit suite.

## Phase 3 — Documentation and closeout

- [x] Update `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`
      to describe the `Promise`, `resolved`/`rejected`, daemon executor,
      primitive-to-Object boxing, and async iterator interface runtime
      slice and the remaining async gaps.
- [x] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [x] Clear pre-existing Ruff lint findings in untouched files so
      `just lint` is green.
- [x] Run `sila facts verify`, write `goals/promise-runtime/evidence.md`
      with a standalone `Verdict: PASS` line and `## Memory Writes`,
      commit with `[goal: promise-runtime]`, certify, run `sila goals`,
      and run `sila handoff`.
