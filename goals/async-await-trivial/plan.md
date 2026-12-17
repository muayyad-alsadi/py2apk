# Plan: Await promises with async def

Design is fixed in [`facts.md`](facts.md). Depends on `promise-runtime`.
This goal handles `async def` and `await`; async generators and `async for`
belong to `async-await-advanced`.

## Phase 1 — Async metadata, `Promise[T]`, and dispatch

- [x] Run `sila prime` and `sila recall "async await Future"`. Claim the
      goal. Run `ripwire . --impact=SYM --legend=compact` for each
      function to edit (`_collect_module_members`, `_compile_class`,
      `_index_functions`, `_index_class`, `_compile_method`,
      `_bind_parameters`, `_store`, `_annotated_value`, `_compile_lambda_body`,
      `_emit_expected_argument`, `_cast_descriptor`).
- [x] Add `Py2APK/compiler_j/async_await.py` with `_AsyncMixin` and
      register it in `_Compiler` (`Py2APK/compiler_j/compiler.py`) and
      handler tables (`EXPR_HANDLERS`, `TYPE_HANDLERS` for `ast.Await`).
- [x] Add `LocalType.promises: dict[str, str]` (keyed by method/function
      name) in `Py2APK/compiler_j/types.py`, plus `self.promises`,
      `self.in_async: bool`, and `self.promise_elements: dict[str, str]`
      on `_CompilerBase`/compiler in `Py2APK/compiler_j/base.py`. Support
      `Promise[T]` and `Promise[None]` annotations erased to
      `Lpy2apk/Promise;` with tracked element types in both compiler and
      indexer. Keep raw `Promise` annotations valid in signatures.
- [x] Teach `module.py` (`_collect_module_members`, `_collect_class_imports`,
      `_compile_class`, `_compile_module`) and `indexer.py`
      (`_index_functions`, `_index_class`) to collect and index
      `ast.AsyncFunctionDef` alongside `ast.FunctionDef`, including inline
      imports inside async bodies. Keep `_bind_generators` from treating
      `ast.AsyncFunctionDef` as a sync generator.
- [x] Reject `async def __init__`, decorated `async def`, nested async
      definitions, `yield`/`yield from` inside `async def`, and missing
      annotations with clear source-located errors.
- [x] Save and restore `in_async` and promise/list metadata around lambda
      bodies in `lambdas.py`; set `in_async = False` inside lambdas so
      `lambda: await x` is rejected.

## Phase 2 — Lowering

- [x] Emit the synthetic `$async$N` `Runnable` class and public scheduling
      wrapper for `ast.AsyncFunctionDef`. Capture `promise`, `self`, and
      parameters in quoted fields. Compile the original body into a
      private body method `$body` (descriptor `()T` or `()V`) with
      `in_async = True` and `lambda_body` for captured `self`. Wrapper
      allocates `Promise`, constructs the task, calls `py2apk/submit`, and
      returns the promise. `run()` wraps `$body` in `.catch
      java/lang/Throwable`; normal return boxes primitives and calls
      `complete(result)`, `-> None` calls `complete(null)`, and the catch
      handler calls `fail(error)`.
- [x] Propagate `promise_elements` across assignments (`p = fetch()`),
      `Promise[T]`/`Promise[None]` annotations, and parameters. Resolve
      element metadata for direct async calls through module functions,
      methods, cross-file imports, aliases, and keyword calls. Reject
      conflicting element annotations, raw unknown promise awaits, and
      awaited `Callable` values. Support `resolved(expr)` element
      inference and `rejected(error)` discard contexts.
- [x] Implement `ast.Await` in `_AsyncMixin`: verify `self.in_async`,
      resolve `py2apk/Promise` element metadata and
      `java/util/concurrent/Future` subtypes, emit `get()Ljava/lang/Object;`,
      and restore the element type. Emit a boxed `checkcast` before
      unboxing primitives (`int`/`bool`/`float`/`double`/`long`) and
      `checkcast` for non-`Object` references/arrays. Pop and return `V`
      for `Promise[None]`; reject storing `V`.
- [x] Add the expected-type hook `_expression_expected(node, wanted)` and
      call it from `_annotated_value`, `_emit_plain_return`,
      `_emit_expected_argument`, and `_cast_descriptor`. Narrow `Future`
      awaits through annotated assignment, return, call argument, and
      `typing.cast(...)`, including primitive unboxing. Note that
      `Future.get()` wraps failures in `ExecutionException`.
- [x] Fix `_restore_yield_type` in `Py2APK/compiler_j/generators.py` to
      emit `checkcast` to the boxed wrapper before `xxxValue`, and update
      affected generator/loop tests. Verify async compile closure pulls all
      `py2apk` `.j` files from `promise-runtime`.

## Phase 3 — Proof in `tests/test_async_await.py`

- [x] Extend `tests/_compile_helpers.py` catalog helpers with concurrent,
      `Promise`, `Future`/`FutureTask`, and base class rows without
      breaking existing tests.
- [x] Add compile table tests for async module functions, methods,
      concurrent fan-out (`p1 = a(); p2 = b()`), `Promise[T]`/`Promise[None]`
      annotations, nested awaits, `-> None` (explicit and fallthrough),
      `await` inside `try`/`except`/`finally` and expressions, `Future`
      await narrowing including primitive results, cross-file calls,
      keyword calls, inline imports, `self` capture, `resolved`/`rejected`,
      and primitive/reference restoration assertions (`checkcast` before
      `intValue`, private `$body`, task `.catch`).
- [x] Add rejection table tests for `await` in sync code/constructor/lambda/
      module expression, non-promise `await`, raw/unknown `Promise` await,
      awaited `Callable` value, `async def __init__`, decorated `async def`,
      `async def` with `yield`/`yield from`, nested async def, stored `V`
      await, mismatched `Promise[T]` annotation, and missing annotations.
- [x] Add a JVM round-trip test with `java -Xverify:all` (skipped when
      JDK or Jasmin is absent) covering value return (`int` and `str`),
      `-> None`, concurrent fan-out overlapping in wall time on distinct
      worker threads, nested await, exception caught by `try`/`except`
      around `await`, `Future` wait/narrowing, and prompt JVM exit. Assert
      Jasmin assembly stderr is empty.
- [x] Add JVM regression coverage for `int` generator `next()` and list
      unboxing after the `checkcast` fix.
- [x] Run `python3 -m unittest tests.test_async_await -v`,
      `just check`, `just lint`, and the full unit suite.

## Phase 4 — Documentation and closeout

- [x] Document the supported `async def`/`await`/`Promise[T]` slice
      (including `resolved`/`rejected`, expected-type `Future` narrowing,
      and the `Future.get()` `ExecutionException` note) in
      `docs/covered.md`, keep async generators/`async for`/`async with`/
      `asyncio`/awaited `Callable` values in `docs/not-covered.md`, and
      update `ROADMAP.md`.
- [x] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [x] Run `sila facts verify`, write `goals/async-await-trivial/evidence.md`
      with a standalone `Verdict: PASS` line and `## Memory Writes`,
      commit with `[goal: async-await-trivial]`, certify, run `sila goals`,
      and run `sila handoff`.
