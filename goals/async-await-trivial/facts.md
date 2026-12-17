# Facts: Await promises with async def

## Priority
This is the requested `async_await_trivial` goal. It is the compiler half
of basic async support and the prerequisite for `async-await-advanced`.

## Current state (verified)

- `ast.AsyncFunctionDef` is not handled. `_collect_module_members`,
  `_collect_class_imports`, `_compile_class` in
  `Py2APK/compiler_j/module.py`, and `_index_functions`/`_index_class` in
  `Py2APK/compiler_j/indexer.py` only match `ast.FunctionDef`. Inline
  imports inside an async body are missed because the class import walker
  only enters `ast.FunctionDef`.
- `ast.Await` is not registered in any `STMT_HANDLERS`, `EXPR_HANDLERS`, or
  `TYPE_HANDLERS` table. Dispatch in `Py2APK/compiler_j/base.py` raises
  `unsupported expression Await`. CPython `ast.parse()` accepts `await`
  inside sync functions, lambdas, and module expressions, so the compiler
  must reject those forms with source-located errors.
- `Py2APK/compiler_j/compiler.py` composes family mixins and merges their
  handler tables in `_CompilerBase.__init_subclass__`. A new async mixin
  belongs beside the existing family modules.
- `_bind_generators` loops over functions and treats every `_has_yield`
  function as a sync generator. Do not send `ast.AsyncFunctionDef` through
  that loop. In this goal, `yield` and `yield from` inside `async def` are
  rejected with a message that points to async generators.
- `_compile_method` sets up a method with `_bind_parameters`,
  `_classify_lists`, then emits statements and a default return. Context
  managers and sync generators save and restore compiler state while they
  compile a synthetic class body. Async task bodies need the same state
  save/restore plus `in_async`, `promise_elements`, and local metadata.
- `_compile_lambda_body` saves instructions, locals, `next_local`,
  `lambda_body`, and `list_elements`, but not `in_async` or promise
  metadata. Lambdas must clear `in_async` so `lambda: await x` is
  rejected and the caller state is restored.
- `LocalType` has methods, generators, fields, static fields, and
  constructor metadata, but no promise metadata. The compiler also needs a
  current-type promise map because test helpers compile a single class
  with an empty `project` map. Cross-file callers use `LocalType.promises`.
- `self.list_elements` is the existing per-variable erased metadata map.
  `_store` clears it for non-list values and rejects an element-type
  change. `promise_elements` should mirror that behavior.
- `_annotated_value` in `module.py` accepts equality or reference
  `checkcast` for annotated assignments. It cannot unbox an awaited
  `Object` to a primitive. `_emit_expected_argument` in `calls.py`,
  `_emit_plain_return` in `module.py`, and `_cast_descriptor` in `base.py`
  do not pass an expected result type into an awaited expression.
  `java.util.concurrent.Future.get()` returns `Object`, so primitive
  results need this expected-type path.
- `_restore_yield_type` in `Py2APK/compiler_j/generators.py` unboxes
  primitives with `invokevirtual java/lang/Integer/intValue()I` directly
  from an `Object` stack value and emits no `checkcast`. The JVM rejects
  that bytecode with `VerifyError: Incompatible object argument for
  function call` under `-Xverify:all` (verified with a generator `next()`
  returning `int`). Await restoration must emit a boxed `checkcast`
  before unboxing; fix the shared helper for all callers and update the
  regression tests.
- `from py2apk import Promise` works when the stdlib module is indexed as
  an extra source. `py2apk.py` compiles the module class `py2apk` and class
  `Promise` as `py2apk/Promise` in `Promise.j`. `resolved` and `rejected`
  are module static functions. `Promise[T]` needs a subscript annotation
  rule in both `module._annotation` and `indexer._type_from_expr`; raw
  `Promise` annotations must stay valid for runtime signatures.
- `java.util.concurrent.Future` and its subtypes live in the project
  `jars.db`. The shared test catalog in `tests/_compile_helpers.py` lacks
  concurrent classes and interface relations; tests must add them.
- `Py2APK/cli_compile.py` `_needs_runtime` is updated in `promise-runtime`
  to include `py2apk.py` for async AST nodes. Verify that the compile
  closure copies all `py2apk` `.j` files for async projects.

## Design constraints and invariants

- **Promise metadata**:
  - An `async def` with return annotation `-> T` compiles to a method whose
    JVM return descriptor is `Lpy2apk/Promise;`. Store
    `promises: dict[str, str]` on `LocalType` keyed by method or function
    name (`name -> element_descriptor`, including `"V"` for `-> None`), so
    callers in the same file and other files know the awaited type of
    `foo()`.
  - Keep `self.promises` on the compiler for the class or module class
    being compiled. Resolve cross-file owner types through
    `project[owner].promises`. This keeps single-class test compilation
    with an empty `project` working.
  - Track promise locals in `self.promise_elements: dict[str, str]` on
    `_CompilerBase` (mirroring `self.list_elements`). Populate it from:
    - annotated local assignment `p: Promise[T] = ...`;
    - annotated parameters `p: Promise[T]` in `_bind_parameters`;
    - assignment `p = expr` when `expr` has known promise element
      metadata.
    - `Promise[T]` erases to `Lpy2apk/Promise;` in JVM descriptors while
      recording `T`. `Promise[None]` records `"V"`.
  - Allow raw `Promise` annotations in method signatures and parameters,
    but store no element. Reject `await` of a raw or unknown `Promise`.
    Reject an annotated promise assignment when the value has a different
    known element type. Clear `promise_elements` when a local is
    reassigned a non-promise value, and reject changing a promise local to
    a different element type.
  - Resolve promise metadata for direct async calls through existing call
    resolution: module functions, same-class and `self` methods, other
    project classes, imported functions and aliases, keyword calls, and
    cross-file imports. For `resolved(expr)` infer the element from the
    argument type (`None` maps to `"V"`). `rejected(...)` has no value;
    require annotated assignment or cast when its result is used, and
    allow it in statement/try contexts as `Object` discard.
  - Calls through a plain `Callable` variable lose the generic element
    metadata. Reject such `await` unless the value is wrapped in a known
    `Promise[T]` annotation.
- **Async body lowering**:
  - Emit a synthetic task class `Class$async$N` (module class `Name$async$N`)
    implementing `java/lang/Runnable`. Capture `promise:
    Lpy2apk/Promise;`, the original `self` for instance methods, and the
    parameters in constructor fields. Quote field names with `json.dumps`.
  - The public async method has the same static/instance access and
    parameters. It allocates `new py2apk/Promise` with `dup` and
    `invokespecial py2apk/Promise/<init>()V`, stores it in a temp local,
    constructs the task class with `promise`, optional `self`, and the
    parameters, calls
    `invokestatic py2apk/submit(Ljava/lang/Runnable;)V`, and returns the
    stored promise.
  - Compile the original body into a **private body method** of the task
    class (descriptor `()T` or `()V`), not inline in `run()`. The body
    method reloads captured fields into locals, sets `self.lambda_body`
    when the original `self` is a local, sets `self.in_async = True`, and
    runs the normal statement/return lowering. Public `return` statements
    therefore use normal JVM returns and `try`/`finally` works. Implicit
    fallthrough returns the existing default for `T` or bare `return` for
    `-> None`.
  - `run()` wraps the body call in `.catch java/lang/Throwable from
    Lstart to Lend using Lfail`. On the normal path it loads `promise`,
    calls `$body`, boxes a primitive result with `_box` when needed, and
    calls `promise.complete(result)`; a `-> None` body passes `null`. The
    catch handler stores the `Throwable` in a local, loads `promise`,
    and calls `promise.fail(error)`.
  - `Promise.get()` on the awaiting thread rethrows the original
    `Throwable`, so `try`/`except` around `await` catches the declared
    type.
  - `_needs_runtime` and compile closure are owned by `promise-runtime`.
    Verify end-to-end compile copies every `py2apk` `.j` file, including
    `Promise.j` and the executor/interface classes.
- **`await expr` lowering**:
  - Valid only when `self.in_async` is true. Set it only while compiling
    an async body, save/restore around synthetic body compilation and
    lambda bodies, and reset it inside `_compile_lambda_body` (and lambda
    type inference). Reject `await` in normal functions, methods,
    constructors, lambdas, and module expressions with the source line.
  - For a `py2apk/Promise` with a known element type, emit
    `invokevirtual py2apk/Promise/get()Ljava/lang/Object;`, then restore
    the element type:
    - `V`: pop the `Object` and return descriptor `V`. Allow this in
      statement and void-return contexts; reject storing `V` to a local.
    - primitive `I/Z/F/D/J`: emit `checkcast` to the boxed wrapper class
      (`java/lang/Integer`, `java/lang/Boolean`, `java/lang/Float`,
      `java/lang/Double`, `java/lang/Long`) before `xxxValue()`. Do not
      copy the missing-checkcast bug from `_restore_yield_type`; fix that
      helper too.
    - reference: `checkcast` to the internal or array type when it is not
      `java/lang/Object;`; leave `Object` unchanged.
  - Accept a `java/util/concurrent/Future` or subtype: test compatibility
    with `_related` against `Lpy2apk/...` or `Ljava/util/concurrent/Future;`.
    Emit `invokeinterface java/util/concurrent/Future/get()Ljava/lang/Object; 1`
    (or equivalent verified call) and return `Object` unless narrowed.
    `Future.get()` wraps task failures in `ExecutionException`; document
    that the original exception is its cause.
  - Narrow a `Future` result through an expected-type hook on the base
    compiler: `_expression_expected(node, wanted)` defaults to
    `_expression(node)` and the async mixin overrides it for `ast.Await`.
    Call this hook from `_annotated_value` for `x: T = await fut`,
    `_emit_plain_return` for `return await fut`,
    `_emit_expected_argument` for call arguments, and `_cast_descriptor`
    for `typing.cast(T, await fut)`. Use the awaited `T` to unbox
    primitives (`checkcast` wrapper then `xxxValue`) or `checkcast`
    references. A `Future` await without an expected type stays `Object`;
    statement-level await may discard it. Reject an expected `V` context
    for a valued `Future` await.
  - Because `await` lowers to a blocking call on a worker thread, it works
    inside `if`, `while`, `for`, `try`/`except`/`finally`, `with`, binary
    expressions, and call arguments without a state machine.
- **Rejections and compatibility**:
  - Reject `async def __init__`, any decorated `async def` (including
    `@contextmanager`), `async def` with `yield` or `yield from`, nested
    async definitions, and `async def` with missing annotations.
  - Preserve inline `import` inside `async def`, parameter names, static
    versus instance dispatch, keyword calls, same-file classes, cross-file
    imports, and module functions. Index class annotations before methods.
  - Keep all generated bytecode verifiable with `java -Xverify:all` and all
    Java APIs at or below `minSdkVersion`.
  - Leave `async for`, `async with`, async generators, and `asyncio` out
    of scope for `async-await-advanced` and docs/not-covered.

## Proof and rejection paths

- Table-driven compile tests:
  - async module function and class method with `await`;
  - concurrent fan-out (`p1 = a(); p2 = b(); await p1 + await p2`) and
    `Promise[T]`/`Promise[None]` parameter/local annotations with
    cross-check errors on conflicting elements;
  - `-> None` async function (explicit bare `return` and implicit fallthrough)
    and statement-level `await work()`;
  - `await` inside `try`/`except`/`finally` and compound expressions;
  - `await` a Java `Future` subtype with `cast(T, await fut)`, annotated
    assignment, return, and call-argument narrowing, including primitive
    `int`/`bool`/`float` results;
  - cross-file async function call, imported alias, keyword call, and
    inline `import` inside `async def`;
  - `self` capture, field updates, and nested local writes in an async
    method;
  - `resolved(expr)` and `rejected(error)` usage;
  - `Promise` metadata conflict, reassignment clearing, and raw promise
    rejection.
- Assert the generated Jasmin contains a `Class$async$N` task class with
  quoted fields, a private body method, `.catch java/lang/Throwable`, a
  `new py2apk/Promise` wrapper, `py2apk/submit`, `complete`/`fail`, and
  boxed restoration (`checkcast` before `intValue`).
- Rejection table: `await` in sync function, constructor, lambda, module
  expression; `await` of a non-promise; `await` of raw/unknown `Promise`
  or `Callable` value; `async def __init__`; decorated `async def`;
  `async def` with `yield`/`yield from`; nested async def; stored `V`
  await; mismatched `Promise[T]` annotation; missing parameter/return
  annotations.
- JVM round-trip test with `java -Xverify:all` (skipped when JDK or Jasmin
  is absent): async value return for `int` and `str`, `-> None`
  fallthrough, concurrent fan-out overlapping in wall time on distinct
  worker threads, nested await, exception propagation caught by
  `try`/`except` around `await`, `Future` wait/narrowing, and prompt JVM
  exit. Assert Jasmin assembly stderr is empty.
- Fix `_restore_yield_type` to emit the boxed `checkcast` before unboxing.
  Update existing generator/loop assertions if needed and add a JVM
  regression test for an `int` generator `next()` and list `get()`.
- Run `tests/test_async_await.py`, `just check`, `just lint`, the full unit
  suite, and quality/doc-drift checks.

## Git Pin Points
- goal claimed: `433da57`
- goal first verification passed: `4b1d03f`
- goal last verification passed: `4b1d03f`
