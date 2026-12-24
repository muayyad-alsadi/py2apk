# Plan: Support sync generator `close()` and temporary-generator loop cleanup

Read [facts.md](facts.md) first. Prerequisite `generator-try-except` is
already complete.

## Phase 1 — Baseline and tests

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `generator close` and `GeneratorExit`. Record each query and match
      count. Run `ripwire . --impact=` for `_emit_generator_dispatch`,
      `_emit_yield`, `_generator_method`, `_emit_for_caught`,
      `_for_inner_generator`, and `lower_yield_from`.
- [ ] Run `just jasmin-snapshot` before editing so Phase 3 can verify
      with `just jasmin-diff` that `range` loops and async classes do
      not change.
- [ ] Add `tests/idioms/generator_close.py` (using `for` + `break` to
      step generators, since `next()` is a separate goal) covering:
      - `g.close()` before first step (state `0` -> no `finally`),
        paused mid-generator (nested `try`/`finally` and `with` reading
        parameters/locals, innermost to outermost), already exhausted,
        repeated `close()`, and `hasNext()` / subsequent loop after
        `close()`.
      - `except Exception` does NOT catch close; bare `except:` and
        `except GeneratorExit:` DO; yielding during close raises
        `RuntimeError`; `KeyError()` in `finally` propagates from
        explicit `close()` and does not re-run on second `close()`.
      - Temporary `for x in gen():` (and `enumerate(gen())`, and
        `for x in bag` where `Bag.__iter__` is a generator) exiting via
        `break`, `return f()` (evaluating `f()` before cleanup), and
        body exception (cleanup before outer `except`); `continue` and
        `for`/`else` do NOT close early; nested loops close innermost
        first; cleanup error on implicit close logs to stderr and
        continues.
      - Named `g = gen(); for x in g: break; for x in g: ...` stays
        paused and resumes (`2, 3`), matching CPython.
      - `yield from subgen()` (including named `subgen`) closes `subgen`
        when the outer generator closes.
      - `with contextlib.closing(gen()) as g:` and `close()` on a
        `Generator[T, None, None]` / `Iterator[T]` parameter.

## Phase 2 — Implement `$inject`, `close()`, loop cleanup, and `closing()`

- [ ] **Step 1 (`GeneratorExit` + `$inject` + `close()`):** Add
      `GeneratorExit` (`Throwable`, not `Exception`) in
      `Py2APK/stdlib/py2apk.py` (and `types.py` / `stdlib_cache.py` /
      `tests/_compile_helpers.py`), run `touch Py2APK/stdlib`. Add
      `$inject` field and resume-label check in `generators.py`, emit
      `close()V` (state `0`/`-1` no-op, `$state = -1` before throw,
      dedicated close-done signal instead of catching
      `NoSuchElementException`, `RuntimeError` on yield during close),
      implement `java/lang/AutoCloseable`, and resolve `close()` in
      `_generator_method` (including `Iterator[T]` checked-cast helper).
- [ ] **Step 2 (Temporary-generator `for` cleanup):** In `loops.py`,
      identify auto-closing sync loops *after* `_iterated_call` (guarding
      out `async for`, `range`, and named generator vars). Open cleanup
      region before `self.loops.append` (for `return`/exception), close
      at `break` label after `orelse`, using an implicit-close helper
      that logs cleanup errors to stderr and continues.
- [ ] **Step 3 (`yield from` close propagation):** Mark `yield from`
      loops in `passes/calls.py` (`lower_yield_from`) so `_for_inner_generator`
      always closes the inner generator when the outer generator closes.
- [ ] **Step 4 (`contextlib.closing`):** Ensure `with closing(gen()) as g:`
      accepts generator types (`base.py` `_compatible` / `AutoCloseable`)
      and preserves `g`'s generator type.
- [ ] Add compile, bytecode-verifier (`-Xverify:all`), and optional D8
      tests in `tests/test_cli_compile_generator.py`.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff` (`range` loops and async classes unchanged),
      targeted tests (`test_cli_compile_generator.py`,
      `test_async_generators.py`, `test_try_exits.py`,
      `test_pythonic_types.py`), `just check`, `just lint`, full tests,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Update `docs/covered.md` and `docs/not-covered.md` (narrowing the
      caveat: keep `send()`, `throw()`, `aclose()`, named-generator GC,
      and `islice`/`any` limits documented). Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Record a `sila case` for `$inject` + `AutoCloseable` generator
      close, run `sila facts verify`, write
      `goals/generator-close/evidence.md` with `Verdict: PASS` and
      `sila/memory-writes/v1`.
- [ ] Remove `.py2apk/jasmin-baseline.json` and temp files; verify
      `sila clean --repo --dry-run` is clean; run `sila handoff` and
      record the ID.
- [ ] Check all tasks in `plan.md`, run `sila gate`, commit with
      `(goals/generator-close/goal.md)` under `feat:`, certify via
      `sila goals certify`, and reconcile `sila goals`.
