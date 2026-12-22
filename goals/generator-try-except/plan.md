# Plan: Repair `try`/`except` in a generator

Read [facts.md](facts.md) first. It has the failing programs and the six
verified causes, including the simplified load-before-switch / spill-all
slot design.

## Phase 1 — Baseline and tests

- [x] Run `sila prime` and record the time. Run `sila recall` for
      `VerifyError`, `generator`, `KeyError`, `except`, and `finally`.
      Record each query and its match count. Run `ripwire . --impact=`
      for `_emit_handler`, `_emit_rethrow`, `_spill_generator_fields`,
      `_reload_generator_fields`, `_compile_generator_body`,
      `_emit_yield`, `_reject_bad_yields`, `_context_body`,
      `_compile_context_generator`, `_track_generator_local`,
      `_define_born`, `_emit_generator_stop`, and `_store_name`.
- [x] Run `just jasmin-snapshot` before any code edit so Phase 3 can
      verify with `just jasmin-diff` that only generator and
      context-manager classes change.
- [x] Add `tests/idioms/generator_try.py` (runnable cases only; no
      compile-error rows, no `next(it)` builtin, no `except Error`, no
      `KeyError("msg")`, and no consumer `break` out of a `finally`
      generator). Cover:
      - Runnable rows from `facts.md` in a plain block, `for` loop, and
        `while` loop, including generators with parameters in
        `try`/`finally`, `with`, and `contextlib.suppress(ValueError)`.
      - Exception raised *before* `yield` in `try` and *after* `yield`
        resumes in `try`.
      - Back-to-back `yield`s inside `try` and `yield` as the last
        statement of `try`.
      - A `yield` in `except`, followed by code after the handler, and
        bare `raise` after a `yield` inside `except` (both anonymous
        `except:` and named `except ValueError as e:`), plus
        `except (ValueError, TypeError) as e:` with a `yield`, and
        combined `try`/`except`/`finally`.
      - Two `except` blocks with the same variable name and different
        exception types (`ValueError` and `KeyError()`), and
        `except ValueError as e` shadowing an earlier local or parameter
        `e: int`.
      - Loop spill edge cases: a local first assigned *after* `yield` in
        a `while` loop (`if i == 0: x = 5`), and `except ... as e`
        shadowing an outer `e` inside a loop.
      - `yield from` inside `try`, `float` locals across `yield`,
        `match` and `+=` inside `try`, captured parameter read in
        `finally`/`with` after resume, and `break`/`continue`/`return`
        inside the generator after a `yield` in `try`/`finally` or
        `with` (cleanup runs once on exit, not on pause).
      - Sync exhaustion: iterate the same generator `it` in two `for`
        loops, catching the uncaught `ValueError` around the first loop
        and confirming the second loop yields nothing.
      - Mark already-passing cases (e.g. `try`/`except` around a full
        loop) as regression guards.
- [x] Add compile, bytecode-structure, and rejection tests to
      `tests/test_cli_compile_generator.py`:
      - Same handler name in separate slots with different descriptors,
        shadowed parameter/local `e`, named and anonymous handlers, and
        multiple yields.
      - Rejected `yield` in `finally` in ordinary generators, async
        generators, and `@contextmanager` functions (both 1-yield in
        `finally` and 2-yield in `try` + `finally`), expecting
        `yield in finally is not supported`, including nested `if`,
        `for`, `while`, `with`, and `try` inside `finalbody`. Confirm
        `@contextmanager` with `yield` in `try` and cleanup in `finally`
        still compiles.
      - State isolation in **both** method orders (normal -> special and
        special -> normal) for both generators and `@contextmanager`:
        effectively-final capture accepted after a reassigning method,
        and reassigned capture rejected after a non-reassigning method.
      - Bytecode assertions (helper scanning generated `.j`): every
        `.field` name is unique; every `putfield`/`getfield` descriptor
        matches the declared field; `$state = -1` is emitted before
        `lookupswitch` with the fetched state on the stack; all
        generator field loads happen once before `lookupswitch` (outside
        all `.catch` spans) and `resume:` labels do not reload fields.
      - Runtime exhaustion check: `hasNext()` returns `False` and a
        direct second `next()` throws `NoSuchElementException`.
      - Optional D8 test that runs on compiled generator classes when a
        cached R8/D8 JAR exists under `~/.cache/py2apk` and skips cleanly
        when absent.
- [x] Add matching async generator cases to
      `tests/test_async_generators.py`: `try`/`except` with `yield` in
      `try`, `except`, and after the block; `try`/`finally` and combined
      `try`/`except`/`finally` cleanup once on exit; back-to-back and
      trailing `yield` in `try`; handler-name reuse; `yield` in
      `finally` rejection; and mark existing `error_after_failure`
      exhaustion test as a regression guard.

## Phase 2 — The repair (in order; one commit per step is allowed)

- [x] **Step 1 (Cause 6 — State isolation):** Save, set
      (`_non_final_names(node)`), and restore `self.non_final_locals` in
      `_compile_generator_body` and `_compile_context_generator` (or
      once in `_compile_special_method` at `module.py:1574`). Save,
      reset, and restore `regions`, `loops`, `handlers`,
      `mutable_lists`, `field_list_ids`, and `local_hints` in
      `_compile_generator_body` and `_context_body` inside `try`/`finally`.
- [x] **Step 2 (Cause 4 — Reject `yield` in `finally`):** Walk
      `ast.Try.finalbody` (including nested `if`, `for`, `while`, `with`,
      `try`, skipping nested `Lambda` and nested definitions) in
      `_reject_bad_yields` and raise `yield in finally is not supported`
      at the `yield` location. Call it from ordinary generator
      compilation, async generator compilation, and at the top of
      `_compile_context_generator` (`generators.py:505`) **before**
      `_split_context_body`. Keep `@contextmanager` with `yield` in
      `try` and cleanup in `finally` working.
- [x] **Step 3 (Cause 5 — Exhaust on uncaught exception):** In
      `_compile_generator_body`, emit the `$state` read, then
      `aload_0; iconst_m1; putfield internal/$state I`, then
      `lookupswitch`, keeping the fetched state on the stack. Keep each
      `yield` writing its next state before `areturn`.
- [x] **Step 4 (Causes 1, 2, and 3 — Slot-based fields, load before
      `lookupswitch`, spill all slots):**
      - Update `self.generator_fields` typing in
        `Py2APK/compiler_j/base.py:243` and every caller (`generators.py`,
        `module.py:1945`, and any `ty` references) to map local slot ->
        `(field_name, descriptor)`. Keep plain `name` for the first slot
        and `name$slot` for later slots; do not allocate a new field on
        repeated stores to the same slot; include captures, active
        handler names (named and synthetic), and `$`-prefixed locals
        from `ast-passes` (excluding `$yield`).
      - Load **all** allocated generator fields once at method entry,
        before `lookupswitch` (outside all `.catch` spans), and remove
        reloads at `resume:` labels.
      - At each `yield`, emit spills for **all** allocated generator
        slots (filled in once the body finishes compiling and all slots
        are known).
      - Skip `_define_born` inside generators (JVM fields already
        default to `0`/`null`).
      - Pop `caught` from `self.locals` after `athrow` in `_emit_rethrow`
        (`Py2APK/compiler_j/exceptions.py:197`).
- [x] Touch nothing under `Py2APK/stdlib`; no cache rebuild is needed
      for this goal.

## Phase 3 — Verification

- [x] Run the targeted JVM verification tests:
      `tests/test_pythonic_types.py` (runs `tests/idioms/generator_try.py`
      against CPython and the JVM with `-Xverify:all`),
      `tests/test_cli_compile_generator.py`,
      `tests/test_async_generators.py`, and `tests/test_try_exits.py`.
- [x] Run `just jasmin-diff` and confirm only generator and
      context-manager classes changed.
- [x] Verify the optional D8 check ran (or record `D8: not available`).
- [x] Update `docs/covered.md` and `docs/not-covered.md`: document
      `try`/`except`/`finally`, `with`, `contextlib.suppress`, and
      `yield from` in sync and async generators, exception exhaustion,
      anonymous and reused handler names, `yield` in `finally`
      rejection, and explicitly note in `docs/not-covered.md` that
      abandoning a generator at a pause (e.g. consumer `break`) does not
      run `finally` or `__exit__` because `close()` is not implemented.
      Run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [x] Run `just check`, `just lint`,
      `python3 -m unittest discover -s tests -v` (measure duration; if
      it exceeds 5 minutes, run with a longer timeout and record the
      duration in `evidence.md` for `sila gate`), and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [x] Record a `sila case` for the load-before-switch / spill-all-slots
      generator frame mechanism (and lessons for the repaired faults).
      Run `sila facts verify`, and record the exit code and violation
      delta. Write `goals/generator-try-except/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1`
      block.
- [x] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 4 — Closure

- [x] Check all completed tasks in `goals/generator-try-except/plan.md`.
- [x] Run `sila gate` before the final commit.
- [x] Commit with `(goals/generator-try-except/goal.md)` under `fix:`.
- [x] Certify: `sila goals certify generator-try-except --evidence=goals/generator-try-except/evidence.md`,
      or `sila goals audit generator-try-except`.
- [x] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
