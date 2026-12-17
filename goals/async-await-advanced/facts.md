# Facts: Lower async generators and async for

## Priority
This is the requested `async_await_advanced` goal. It builds directly on
`promise-runtime` and `async-await-trivial`.

## Current state (verified)

- Synchronous generators are implemented in
  `Py2APK/compiler_j/generators.py`. `_GeneratorsMixin` detects `yield`,
  creates synthetic `$gen$N` classes, spills captured locals into fields,
  uses `$state` with `lookupswitch` resume labels, implements `hasNext`
  and `next()Ljava/lang/Object;`, and boxes/checkcasts yielded elements.
- **Critical JVM caveat in existing sync generators**:
  `Py2APK/compiler_j/generators.py` (`_emit_generator_stop`) and
  `Py2APK/compiler_j/loops.py` (`_for_generator`) currently emit
  `java/lang/NoSuchElementException`. That class does not exist in the JVM;
  the real JDK and Android API-1 class is
  `java/util/NoSuchElementException`. Fix both sites in this goal. Update
  the existing assertions in `tests/test_cli_compile_generator.py` and
  `tests/test_cli_compile_stdlib.py`, and add a JVM regression test for
  sync generator exhaustion and `for`/`else`.
- The shared `_restore_yield_type` helper in `generators.py` lacks a
  `checkcast` before primitive unboxing. The JVM rejects
  `invokevirtual java/lang/Integer/intValue()` on an `Object` stack value
  under `-Xverify:all`. `async-await-trivial` fixes this helper. Async
  generator and `async for` tests depend on that fix.
- `for` over a generator is implemented in `Py2APK/compiler_j/loops.py`
  `_for_generator`: it catches exhaustion around `next()`, binds/unpacks
  the element, and wires `break`, `continue`, and `else` through
  `self.loops`.
- `ast.AsyncFor` and `ast.AsyncWith` have no handler in `STMT_HANDLERS`.
  `collections.abc.AsyncIterator` and `AsyncIterable` are not accepted by
  `_record_abc_import` in `Py2APK/compiler_j/module.py` or by
  `_type_alias_target` in `Py2APK/compiler_j/indexer.py`; only `Iterator`
  and `Callable` are accepted.
- `Py2APK/compiler_j/generators.py` has `_iterator_slice` for `Iterator[T]`;
  async generator annotations need an analogous slice/element rule for
  `AsyncIterator[T]` and `AsyncIterable[T]`.
- Promise-runtime emits the interfaces `py2apk/AsyncIterator` (method
  `__anext__()Lpy2apk/Promise;`) and `py2apk/AsyncIterable` (method
  `__aiter__()Lpy2apk/AsyncIterator;`) into `py2apk.j.list`. The compiler
  invokes those interface methods by fixed descriptors; no catalog row is
  needed for `py2apk` runtime classes.
- The shared daemon executor from `promise-runtime` is a multi-worker pool,
  so `__anext__()` scheduling work while `async for` awaits on another
  worker thread cannot self-deadlock.
- Sync generator restrictions that carry over: only `Expr(Yield)` statements
  are lowered, yielded value must match element type, `-> None` is
  rejected for a generator, bare `return` finishes iteration, `yield from`
  and yield-in-lambda are rejected.
- `Py2APK/compiler_j/calls.py` has `_builtin_call_body` and
  `_builtin_result_body`; `anext` is not a builtin today. `_expr_statement`
  in `loops.py` calls `_expression` and pops non-`V` results.
- `Py2APK/compiler_j/async_await.py` from `async-await-trivial` holds
  `_AsyncMixin`, `self.promises`, `self.promise_elements`, and
  `self.in_async`. `async-await-trivial` rejects `async def` with `yield`;
  this goal replaces that rejection.

## Design constraints and invariants

- **Async generator execution model**:
  - An `async def` containing `yield` is an async generator. Its public
    method returns a synthetic class `Class$agen$N` synchronously (like a
    sync generator creates its iterator) and does not submit work at the
    call. `Class$agen$N` captures parameters/`self` and spills locals using
    `_GeneratorsMixin`'s spill/reload and `lookupswitch` helpers.
  - `Class$agen$N` implements `py2apk/AsyncIterator` and
    `py2apk/AsyncIterable`, and has:
    - `.implements py2apk/AsyncIterator` and
      `.implements py2apk/AsyncIterable`;
    - `__aiter__()Lpy2apk/AsyncIterator;` returning `this` (`aload_0 areturn`);
    - private `$step()Ljava/lang/Object;` running the `yield` state machine
      synchronously, setting `$state = -1` and throwing
      `java/util/NoSuchElementException` when exhausted. `$step()` runs on
      a worker thread, so `await`/`async for` inside an async generator
      body work normally with no second state machine. Compile `$step()`
      body with `self.in_async = True`;
    - public `__anext__()Lpy2apk/Promise;` creating a `py2apk/Promise` and
      submitting a small step `Runnable` (e.g., `Class$agen$N$step`) via
      `py2apk/submit` that guards concurrent calls, calls `this.$step()`,
      resets the running flag before settlement, and completes the promise
      with the yielded `Object` or fails it with any `Throwable` (including
      `java/util/NoSuchElementException` on exhaustion).
  - Add a concurrent `__anext__` guard in the step `Runnable`: hold an
    `AtomicBoolean` field on the generator. First compare-and-set false to
    true; if already running, fail that call's `Promise` with
    `java/lang/IllegalStateException` (`"asynchronous generator is already
    running"`) and return. On success or failure reset the flag to false
    before calling `promise.complete`/`promise.fail`, so the next step can
    run and the `AtomicBoolean` write publishes state to the next worker.
    Add a rejection/JVM test for concurrent manual `anext`/`__anext__`.
  - Track async generator metadata separately from sync generators
    (`LocalType.async_generators: dict[str, str]` mapping
    `Class$agen$N -> element_descriptor`, plus compiler local map and
    aggregation over `project` values) so `next()`/`hasNext()` stay
    sync-only and `__anext__()` returns `Lpy2apk/Promise;`. Never route
    `ast.AsyncFunctionDef` through `_bind_generators`.
  - Async generator return annotations accept `-> T`,
    `-> AsyncIterator[T]`, and `-> AsyncIterable[T]` (`T` is the yielded
    element type). Reject raw `AsyncIterator`/`AsyncIterable` without a
    subscript, missing annotations, `-> None` with `yield`, `yield from`,
    `return value`, wrong yielded type, and yield in a lambda. Reuse
    `_reject_bad_yields` and send `NoSuchElementException` to
    `java/util/NoSuchElementException`.
  - Quote synthetic field names with `json.dumps` (Jasmin 3.0.3 field
    quoting rule) and assert Jasmin stderr is empty in JVM tests.
- **Async iterator annotations**:
  - In `module.py` (`_record_abc_import`, `_named_subscript_annotation`)
    and `indexer.py` (`_type_alias_target`, `_named_subscript_type`), map
    `AsyncIterator[T]` from `collections.abc` to erased descriptor
    `Lpy2apk/AsyncIterator;` and `AsyncIterable[T]` to
    `Lpy2apk/AsyncIterable;`. Store the element `T` for parameters/locals
    in a compiler metadata map mirroring `promise_elements`. Reject
    unsupported standalone forms (no subscript, extra subscript args,
    unknown element types) with clear errors.
  - For a loop over `AsyncIterator[T]`/`AsyncIterable[T]` parameters or
    locals, use the stored element type. `AsyncIterator` already is the
    iterator; `AsyncIterable` requires one `__aiter__()` call.
  - User classes that define `__aiter__` and an `async def __anext__`
    compile with `.implements py2apk/AsyncIterator` and
    `.implements py2apk/AsyncIterable` when their descriptors match
    (`__anext__ -> Promise`, `__aiter__ -> AsyncIterator`). If
    `__aiter__` returns a concrete class descriptor, emit a small bridge
    `__aiter__()Lpy2apk/AsyncIterator;` that calls the concrete method and
    returns its result. Update `_compatible`/`_related` and `LocalType`
    indexing so such project classes satisfy the interface parameters and
    cross-file calls see their `__anext__` element from
    `LocalType.promises`.
- **`anext(it)` builtin**:
  - Lower `anext(it)` and `anext(it, default)` in `_builtin_call_body`
    and `_builtin_result_body` to `it.__anext__()` returning descriptor
    `Lpy2apk/Promise;` and attach the iterator's element metadata to the
    call so `await anext(gen)` and `p = anext(gen); await p` restore `T`
    cleanly. The default resolves on `NoSuchElementException` through
    `py2apk/anext_default`. Calls work inside and outside async
    definitions, call `__anext__` directly, and reject keywords,
    non-async iterators, and `AsyncIterable[T]` annotations.
- **`async for target in iterable` lowering**:
  - Allowed only inside an async definition (`self.in_async == True`,
    including async generators). Register `ast.AsyncFor` in `_AsyncMixin`
    `STMT_HANDLERS`; reject sync contexts with a source-located error.
  - Resolves async iterables from:
    - synthetic `Class$agen$N` descriptors (element from
      `LocalType.async_generators`/compiler map); treat the generated
      object as an `AsyncIterator` directly or call its interface
      `__aiter__()`;
    - user classes exposing `__aiter__` and `async def __anext__`
      (element from `LocalType.promises["__anext__"]`);
    - `AsyncIterator[T]`/`AsyncIterable[T]` interface annotations (element
      from local annotation metadata).
  - Acquires the async iterator once (`__aiter__()` for iterables; direct
    `__anext__` on an `AsyncIterator`), loops calling
    `invokeinterface py2apk/AsyncIterator/__anext__()Lpy2apk/Promise;`
    then `invokevirtual py2apk/Promise/get()Ljava/lang/Object;`, catches
    `java/util/NoSuchElementException` around that call pair to exit to
    `orelse` (pop thrown value before `orelse`), restores/unboxes the
    element with `checkcast` before primitive unboxing, stores/unpacks
    `target` like `_for_generator`, and reuses `self.loops` for `break`,
    `continue`, and `else`.
  - Reject `async for` over arrays, lists, strings, sync generators,
    `AsyncIterator`/`AsyncIterable` without subscript, and objects lacking
    `__aiter__`/`__anext__`.
  - Keep `async with`, `asynccontextmanager`, `aclosing`, and `asyncio`
    out of scope and rejected.
- **Rejections**:
  - `async for` in a sync function/method;
  - `async for` over arrays, lists, sync generators, or objects lacking
    `__aiter__`/`__anext__`;
  - `async def` with `yield from`, a yielded value of the wrong type,
    `-> None` with `yield`, or `return value` inside an async generator;
  - raw or unsupported `AsyncIterator`/`AsyncIterable` annotations;
  - `anext()` with keywords, a non-async iterator, or `AsyncIterable[T]`;
  - `async with`, `asynccontextmanager`, and async closing helpers.
- Keep all generated bytecode verifiable with `java -Xverify:all`.

## Proof and rejection paths

- Compile tests assert synthetic `$agen$N` classes expose
  `.implements py2apk/AsyncIterator` and `.implements py2apk/AsyncIterable`,
  `__aiter__`, `__anext__`, `$step`, and the step `Runnable`, emit
  `java/util/NoSuchElementException` on exhaustion (not `java/lang`),
  schedule `$step` through `py2apk/submit`, use the `AtomicBoolean`
  concurrency guard, and box/checkcast elements like sync generators.
- Compile tests assert `async for` emits `__aiter__` when needed,
  `__anext__`, `Promise.get`, `.catch java/util/NoSuchElementException`,
  target store/unpack, and `break`/`continue`/`else`, plus `anext(gen)`
  and `AsyncIterator[T]`/`AsyncIterable[T]` annotations/parameters and
  user class implicit interfaces/bridges.
- Regression compile and JVM tests assert sync generators and `for` over
  generators use `java/util/NoSuchElementException`, and `int` generator
  `next()` verifies and unboxes with a boxed `checkcast`.
- Rejection table covers `async for` in sync code, `async for` over sync
  arrays/lists/generators, missing `__aiter__`/`__anext__`, raw or
  unsupported `AsyncIterator`/`AsyncIterable` annotations, `anext` default
  form/keywords/outside async, `yield from`, wrong yielded type,
  `return value`, `-> None` async generator, and `async with`.
- JVM round-trip test with `java -Xverify:all` (skipped when JDK/Jasmin is
  absent):
  - finite async generator yields a sequence consumed by `async for`;
  - `break`, `continue`, and `else` (both normal exhaustion and `break`
    skipping `else`) behave correctly;
  - async generator awaits a `Promise`/`Future` inside a loop between
    `yield`s;
  - `await anext(gen)` steps an async generator manually;
  - user-defined class with `__aiter__` and `async def __anext__` works in
    `async for`, including via `AsyncIterator[T]`/`AsyncIterable[T]`
    parameter annotations;
  - concurrent manual `anext(gen)` calls fail one promise with
    `IllegalStateException` and leave the generator usable;
  - captured `self` updates persist across yields;
  - sync generator and generator-loop exhaustion regression cases;
  - prompt JVM exit and empty Jasmin assembly stderr.
- Run `tests/test_async_generators.py`, `tests/test_cli_compile_generator.py`,
  `tests/test_cli_compile_stdlib.py`, `just check`, `just lint`, full unit
  suite, and quality/doc-drift checks.

## Git Pin Points
- goal claimed: `b482a6e`
- goal first verification passed: `1cb48f2`
- goal last verification passed: `9e3166c`
