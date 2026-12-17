# Facts: Add Promise and shared executor runtime

## Priority
Intermediate state for `async-await-trivial` and `async-await-advanced`.
No user syntax changes here; this goal gives both async goals one runtime
contract and one daemon worker pool. It also provides the two tiny async
iterator interfaces that `async-await-advanced` needs for erased
`AsyncIterator[T]` and `AsyncIterable[T]` annotations.

## Current state (verified)

- `Py2APK/stdlib/py2apk.py` holds the compiler helper types and methods
  (`Error`, `slice_start`, `slice_stop`, `chr`, `str_join`, `range`). It
  imports `collections.abc.Iterator`, `java.lang.Exception`, and
  `java.lang.StringBuilder`. It has no `Promise` or executor code.
- `Py2APK/compiler_j/module.py` already supports compiler intrinsics for
  `py2apk` via `_compile_chr_intrinsic`. `_compile_method` routes only
  class `py2apk` method `chr` to that intrinsic.
- `emit()` compiles the module class `py2apk` to `py2apk.j`. Top-level
  classes in `py2apk.py` become `<ClassName>.j` in the same output
  directory. `Error` is `Error.j` with `.class public py2apk/Error`; a
  new `Promise` class will be `Promise.j` with `py2apk/Promise`. The
  current cached `py2apk.j.list` has `py2apk.j`, `py2apk$gen$1.j`, and
  `Error.j`. Extra classes appended by an intrinsic join that list.
- `Py2APK/stdlib_cache.py` builds the stdlib cache against a fixed
  `_runtime_catalog` table. It inserts `classes` and `methods` rows now.
  It does not insert `class_interfaces` rows today; `JarCatalog` needs
  those rows for interface lookup and subtype checks. Every Java type or
  method used by `Py2APK/stdlib/py2apk.py` must exist in
  `_RUNTIME_CLASSES` and `_RUNTIME_METHODS` with exact JVM descriptors.
- `ty-stubs/` currently has `java/lang.pyi`, `java/io.pyi`, `java/net.pyi`,
  and `java/util/zip.pyi`. A new `java.util.concurrent.atomic` submodule
  needs a package directory. Use
  `ty-stubs/java/util/concurrent/__init__.pyi` and
  `ty-stubs/java/util/concurrent/atomic.pyi`; do not add a
  `concurrent.pyi` file beside a `concurrent/` directory.
- Module constants in `Py2APK/compiler_j/module.py` are literal-only
  (`_MODULE_CONSTANT_TYPES`). A Python-level lazy singleton field cannot be
  expressed in `Py2APK/stdlib/py2apk.py` today.
- `Py2APK/cli_compile.py` `_needs_runtime` adds the packaged `py2apk.py`
  only for `for`, `chr`, and `range`. Async syntax (`ast.AsyncFunctionDef`,
  `ast.Await`, `ast.AsyncFor`) must also pull in `py2apk.py`. A source
  that imports `py2apk` already pulls the module through `_closure`.
- Template `minSdkVersion` values are 23, 33, and 35. Platform API data
  lists `Future`, `ExecutorService`, `Executors`, `ThreadFactory`,
  `Runnable`, `Semaphore`, and `AtomicBoolean` at API 1.
  `CompletableFuture` and `ForkJoinPool.commonPool()` start at API 24, so
  do not use them for API 23 projects.
- `CountDownLatch.await()` cannot be called from Python source because
  `await` is a reserved Python keyword (`SyntaxError` in `ast.parse`).
- Subclassing `FutureTask` would require `super().__init__(...)`, which
  belongs to the separate `super-init` goal. Using composition avoids any
  dependency on `super-init`.
- `Py2APK/compiler_j/calls.py` `_emit_expected_argument` and
  `_types_match` do not box primitive arguments for `java.lang.Object`
  parameters. `Promise.complete(1)` and `resolved(1)` need that boxing.
- `tests/_compile_helpers.py` `_alias_catalog` inserts method rows but no
  `classes` rows. Runtime and async JVM tests need shared class and
  interface rows.
- Jasmin 3.0.3 accepts `.interface public abstract Name` for interface
  classes. Jasmin field names must be quoted with `json.dumps` when they
  can contain uppercase letters or underscores.
- The compiler has no `@staticmethod` or `@classmethod` support:
  `_method_signature` requires a leading `self` and rejects other
  decorators. Class static factory methods cannot be written in Python.

## Design constraints and invariants

- Add a `Promise` class in `Py2APK/stdlib/py2apk.py` using composition
  (no `FutureTask` subclassing, no `CountDownLatch.await()`):
  - Fields: `value: Object`, `error: Throwable`, `sem: Semaphore`, and
    `settled: AtomicBoolean`.
  - Define `__init__(self) -> None` and initialize every field:
    `self.value = None`, `self.error = None`, `self.sem = Semaphore(0)`,
    and `self.settled = AtomicBoolean(False)`. Uninitialized Java fields
    stay null and would crash `complete`.
  - `complete(self, value: Object) -> None`: calls
    `self.settled.compareAndSet(False, True)`; if true, stores `value`
    and calls `self.sem.release()`. A second settlement call is a safe
    no-op.
  - `fail(self, error: Throwable) -> None`: calls
    `self.settled.compareAndSet(False, True)`; if true, stores `error`
    and calls `self.sem.release()`. A second settlement call is a safe
    no-op.
  - `get(self) -> Object`: calls `self.sem.acquire()`, immediately calls
    `self.sem.release()` so repeated or concurrent waiters never block.
    It rethrows `self.error` when it is not None. Otherwise it returns
    `self.value`. `release()` happens-before `acquire()` under the Java
    Memory Model, so `value` and `error` are safely visible across
    threads. An `InterruptedException` from `acquire()` may propagate.
  - `is_done(self) -> bool`: returns `self.settled.get()`. Do not use
    `availablePermits() > 0`: a waiter briefly takes the only permit
    between `acquire()` and `release()` and would make `is_done()` false
    after settlement.
- Add module-level helpers `resolved(value: Object) -> Promise` and
  `rejected(error: Throwable) -> Promise`. They create a `Promise` and
  call `complete` or `fail`, then return it. Do not use `Promise.resolved`
  or `Promise.rejected` because the compiler has no class static methods.
  Keep raw `Promise` annotations valid in runtime signatures and
  interface descriptors. `async-await-trivial` rejects `await` of a raw
  `Promise` whose element type is unknown.
- Teach project call argument matching and emission to box primitive
  arguments when the parameter descriptor is `Ljava/lang/Object;`. Use
  the existing `_BOX_METHODS` wrapper classes and `_box` helper. This
  applies to calls such as `promise.complete(1)` and `resolved(1)`.
  Keep null and reference arguments unchanged. Do not change general
  local or field assignment rules for `Object`.
- The shared executor must be lazily created once per process, reused,
  and backed by **daemon** threads so short-lived JVM runs
  (`java -Xverify:all`) do not hang after `main()` returns:
  - Emit a small static holder `py2apk$ExecutorHolder` and a daemon
    `py2apk$DaemonFactory` from `Py2APK/compiler_j/module.py` when
    compiling `py2apk.executor()` (same intrinsic pattern as
    `_compile_chr_intrinsic`). Put them in `extra_classes` as
    `py2apk$ExecutorHolder.j` and `py2apk$DaemonFactory.j`.
  - `py2apk$ExecutorHolder` has a static field for the singleton and a
    `<clinit>` that calls
    `Executors.newCachedThreadPool(new py2apk$DaemonFactory())`. JVM
    class initialization guarantees lazy, thread-safe, one-time creation
    without mutable module globals. Use quoted field names or lowercase
    names.
  - `py2apk$DaemonFactory` implements `java/util/concurrent/ThreadFactory`.
    `newThread(Runnable) -> Thread` constructs `new Thread(runnable)`,
    calls `Thread.setDaemon(true)`, and returns the thread.
  - `py2apk.executor() -> ExecutorService` intrinsic loads that static
    field and returns it. The multi-worker cached pool prevents
    nested-await deadlock.
  - `py2apk.submit(task: Runnable) -> None` in `py2apk.py` calls
    `executor().execute(task)`.
- Emit two tiny interface classes with the same intrinsic or a companion
  `py2apk` intrinsic:
  - `py2apk/AsyncIterator` interface with
    `public abstract __anext__()Lpy2apk/Promise;`.
  - `py2apk/AsyncIterable` interface with
    `public abstract __aiter__()Lpy2apk/AsyncIterator;`.
  - Put them in `extra_classes` files `AsyncIterator.j` and
    `AsyncIterable.j` and in `py2apk.j.list`. Tests must verify the list
    and Jasmin assembly.
  - Do not extend the Python compiler to emit `.interface` from class
    syntax.
- Add the needed Java classes, interface rows, and method descriptors to
  `_runtime_catalog` in `Py2APK/stdlib_cache.py`:
  - classes: `java/lang/Object`, `java/lang/Thread`,
    `java/lang/Runnable` (`is_interface = 1`),
    `java/util/concurrent/ThreadFactory` (`is_interface = 1`),
    `java/util/concurrent/Executor` (`is_interface = 1`),
    `java/util/concurrent/ExecutorService` (`is_interface = 1`),
    `java/util/concurrent/Future` (`is_interface = 1`),
    `java/util/concurrent/Executors`,
    `java/util/concurrent/Semaphore`,
    `java/util/concurrent/atomic/AtomicBoolean`.
  - class interface relation: `ExecutorService` implements `Executor`.
    Add a `_RUNTIME_INTERFACES` table and insert it in
    `_runtime_catalog`.
  - methods used by `py2apk.py` and the intrinsic with exact descriptors:
    `Semaphore.<init>(I)V`, `Semaphore.release()V`,
    `Semaphore.acquire()V`; `AtomicBoolean.<init>(Z)V`,
    `AtomicBoolean.compareAndSet(ZZ)Z`, `AtomicBoolean.get()Z`;
    `Thread.<init>(Ljava/lang/Runnable;)V`,
    `Thread.setDaemon(Z)V`; `Executors.newCachedThreadPool` with
    `Ljava/util/concurrent/ThreadFactory;` and result
    `Ljava/util/concurrent/ExecutorService;`;
    `Executor.execute` with `Ljava/lang/Runnable;` and result `V`;
    `ThreadFactory.newThread` with `Ljava/lang/Runnable;` and result
    `Ljava/lang/Thread;`; `Future.get()Ljava/lang/Object;`.
    Use the correct opcodes: `invokespecial` for constructors,
    `invokeinterface` for interfaces, `invokestatic` for statics, and
    `invokevirtual` for concrete instance methods.
- Extend `ty-stubs/java/lang.pyi` with `Runnable` and `Thread`
  (`__init__(Runnable)` and `setDaemon(bool)`).
  Add `ty-stubs/java/util/concurrent/__init__.pyi` with `Executor`,
  `ExecutorService`, `Executors`, `ThreadFactory`, `Future`, `Semaphore`,
  and matching method signatures. Add
  `ty-stubs/java/util/concurrent/atomic.pyi` with `AtomicBoolean`.
  `just check` must pass.
- Verify that `ensure_stdlib_jasmin()` writes all generated `.j` files
  into `py2apk.j.list` (`Promise.j`, `AsyncIterator.j`, `AsyncIterable.j`,
  `py2apk$ExecutorHolder.j`, and `py2apk$DaemonFactory.j` beside
  `py2apk.j` and `Error.j`) so `_copy_cached` copies every class into
  projects. Touch `Py2APK/stdlib` after edits.

## Proof and rejection paths

- Unit tests assert `ensure_stdlib_jasmin()` compiles `py2apk.py`, emits
  the exact holder, daemon factory, interface, and promise entries in
  `py2apk.j.list`, compiles `Promise` with the expected `py2apk/Promise`
  class, and includes all needed class, interface relation, and method
  rows in `_runtime_catalog`.
- Compile tests assert primitive arguments box for `Promise.complete(1)`
  and `resolved(1)` (`Integer.valueOf`) and that `rejected(Error())` is
  accepted when catalog class rows exist.
- A JVM round-trip test with `java -Xverify:all` (skipped when JDK or
  Jasmin is absent) verifies:
  - `Promise` completion with `None`, boxed primitives, and reference
    objects;
  - repeated and concurrent `get()` calls on the same `Promise`;
  - first-settlement-wins idempotency (`complete` and `fail` in both
    orders; second call is ignored);
  - `fail()` rethrows the stored `Throwable` on `get()`;
  - `resolved()` and `rejected()` helpers work;
  - `is_done()` is false before settlement and true after a waiter
    returns;
  - two submitted tasks reuse the same executor, run on daemon threads,
    and the JVM process exits promptly without `System.exit`; use a tight
    subprocess timeout;
  - a task awaiting another submitted task completes without deadlock;
  - The `java/util/NoSuchElementException` sync generator fix belongs to
    the advanced goal; it is not needed here.
  - Assert every Jasmin assembly run writes empty stderr.
- Rejection tests cover `_needs_runtime` detection for async AST nodes
  and plain non-runtime classes (negative), and unresolved stdlib or
  catalog symbols.
- Run `just check`, `just lint`, `tests/test_async_runtime.py`, and the
  full unit suite. Update `docs/covered.md`, `docs/not-covered.md`, and
  `ROADMAP.md`.

## Git Pin Points
- goal claimed: `b5b358c`
- goal first verification passed: `ec854c1`
- goal last verification passed: `ec854c1`
