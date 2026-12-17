# Plan: Lower async generators and async for

Design is fixed in [`facts.md`](facts.md). Depends on `promise-runtime`
and `async-await-trivial`.

## Phase 1 — Async generator metadata and lowering

- [x] Run `sila prime` and `sila recall "async generator __anext__"`.
      Claim the goal. Run `ripwire . --impact=SYM --legend=compact` for
      each function to edit (`_record_abc_import`, `_bind_generators`,
      `_compile_generator_method`, `_emit_generator_stop`, `_for_generator`,
      `_for_statement`, `_builtin_call_body`, `_builtin_result_body`,
      `_compile_class`).
- [x] Fix the existing sync generator exception typo in `generators.py`
      and `loops.py` from `java/lang/NoSuchElementException` to
      `java/util/NoSuchElementException`. Update the assertions in
      `tests/test_cli_compile_generator.py` and
      `tests/test_cli_compile_stdlib.py`.
- [x] Add `collections.abc.AsyncIterator` and `AsyncIterable` support in
      `Py2APK/compiler_j/module.py` (`_record_abc_import`,
      `_named_subscript_annotation`), `Py2APK/compiler_j/indexer.py`,
      and `Py2APK/compiler_j/types.py` (`LocalType.async_generators`,
      promise/iterator metadata). Map `AsyncIterator[T]` to
      `Lpy2apk/AsyncIterator;` and `AsyncIterable[T]` to
      `Lpy2apk/AsyncIterable;`, store element metadata for parameters and
      locals, and reject raw or malformed forms cleanly.
- [x] Detect `yield` inside `ast.AsyncFunctionDef` (replacing the trivial
      goal's async-yield rejection for supported async generators), accept
      `-> T`, `AsyncIterator[T]`, and `AsyncIterable[T]`, reject raw
      annotations, `-> None` with yield, `yield from`, wrong yielded type,
      and `return value`, and register synthetic `Class$agen$N`
      descriptors without routing through `_bind_generators`.
- [x] Emit the synthetic `$agen$N` class reusing `_GeneratorsMixin` state
      machine helpers: `.implements py2apk/AsyncIterator` and
      `py2apk/AsyncIterable`, `__aiter__()Lpy2apk/AsyncIterator;` returning
      `this`, private `$step()Ljava/lang/Object;` compiled with
      `in_async = True` throwing `java/util/NoSuchElementException` on
      exhaustion, and `__anext__()Lpy2apk/Promise;` scheduling a step
      `Runnable` via `py2apk/submit`. The step runnable uses an
      `AtomicBoolean` guard to fail concurrent calls with
      `IllegalStateException`, resets the flag before settlement, and
      boxes/checkcasts yielded values. Quote synthetic field names with
      `json.dumps`.

## Phase 2 — `async for`, `anext()`, and user async iterables

- [x] Register `ast.AsyncFor` in the async mixin `STMT_HANDLERS`. Verify
      `self.in_async`; reject sync contexts.
- [x] Resolve async iterables from synthetic `$agen$N` descriptors,
      `AsyncIterator[T]`/`AsyncIterable[T]` annotation metadata, and user
      classes exposing `__aiter__` and `async def __anext__`. Acquire the
      iterator once where needed, call
      `__anext__` + `Promise.get()`, catch
      `java/util/NoSuchElementException`, restore/unbox with `checkcast`,
      store/unpack targets, and reuse `self.loops` for
      `break`/`continue`/`else`. Reject sync arrays/lists/iterators.
- [x] For user classes with matching `__aiter__`/`__anext__`, emit
      `.implements py2apk/AsyncIterator` and `py2apk/AsyncIterable`,
      emit a concrete-return `__aiter__` bridge when needed, and update
      `_compatible`/`_related` plus indexer metadata so interface
      parameters and cross-file calls accept them.
- [x] Add `anext(it)` and `anext(it, default)` builtin lowering in
      `calls.py`/`async_await.py` returning a typed `Promise` for
      `await anext(gen)` and tracking promise metadata for
      `p = anext(gen)`. The default resolves on `NoSuchElementException`,
      calls work outside async definitions, and keywords, non-async
      iterators, and `AsyncIterable[T]` stay rejected.
- [x] Verify `async with`, `asynccontextmanager`, and `aclosing` remain
      rejected with clear errors.

## Phase 3 — Proof in `tests/test_async_generators.py`

- [x] Extend `tests/_compile_helpers.py` for any additional catalog rows
      (`java/util/NoSuchElementException`, `AtomicBoolean`, user async
      iterator signatures) needed by async generator tests.
- [x] Add compile table tests for async generator methods/functions,
      `AsyncIterator[T]`/`AsyncIterable[T]` return and parameter
      annotations, multiple yields, loops and `await` inside async
      generators, `anext(gen)`, concurrent `__anext__` guard bytecode,
      user-defined `__aiter__`/`__anext__` with implicit interfaces and
      bridge, `async for` targets (name and tuple), and
      `break`/`continue`/`else`.
- [x] Add rejection table tests for `async for` in sync code and over
      sync arrays/lists/generators, missing `__aiter__`/`__anext__`, raw
      or malformed `AsyncIterator`/`AsyncIterable` annotations, `anext`
      default form/keywords/outside async, async yield wrong element type,
      `-> None` async generator, `yield from`, `return value`, and
      `async with`.
- [x] Add a JVM round-trip test with `java -Xverify:all` (skipped when
      JDK/Jasmin is absent) covering sequence consumption, exhaustion and
      `else`, `break`/`continue`, `await` inside generator body,
      `await anext(gen)`, user-defined async iterator via interface
      annotation, concurrent manual `anext` rejection and continued use,
      captured `self`, and prompt JVM exit. Assert Jasmin assembly stderr
      is empty.
- [x] Add sync generator regression tests for
      `java/util/NoSuchElementException` and `int` `next()` unboxing with
      boxed `checkcast`.
- [x] Run `python3 -m unittest tests.test_async_generators -v`,
      `tests.test_cli_compile_generator`, `tests.test_cli_compile_stdlib`,
      `just check`, `just lint`, and the full unit suite.

## Phase 4 — Documentation and closeout

- [x] Document async generators, `async for`, `anext()`, concurrent
      `anext` rejection, and `AsyncIterator`/`AsyncIterable` in
      `docs/covered.md`, list `async with`/`asynccontextmanager`/`aclosing`
      and remaining async gaps in `docs/not-covered.md`, and update
      `ROADMAP.md`. Mention the sync generator exception fix.
- [x] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [x] Run `sila facts verify`, write `goals/async-await-advanced/evidence.md`
      with a standalone `Verdict: PASS` line and `## Memory Writes`,
      commit with `[goal: async-await-advanced]`, certify, run `sila goals`,
      and run `sila handoff`.
