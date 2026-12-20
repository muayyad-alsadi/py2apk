# Plan: Repair `try`/`except` in a generator

Read [facts.md](facts.md) first. It has the failing programs and the six
verified causes, including the corrected state-isolation cause.

## Phase 1 — Failing tests

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `VerifyError`, `generator`, `KeyError`, `except`, and `finally`.
      Record each query and its match count. Run `ripwire . --impact=_emit_handler`,
      `--impact=_spill_generator_fields`, `--impact=_compile_generator_body`,
      and `--impact=_emit_yield`.
- [ ] Add `tests/idioms/generator_try.py`. `tests/test_pythonic_types.py`
      discovers it automatically, runs it on the JVM and CPython, and
      requires `def main(args: list[str]) -> None:` with no top-level
      side effects. Use only the supported subset; do not import Java
      names in the idiom. Cover:
      - Each program from the table in `facts.md` in a plain block, a
        `for` loop, and a `while` loop.
      - Exception raised *before* `yield` in `try` and exception raised
        *after* `yield` resumes in `try`.
      - Back-to-back `yield`s inside `try` and `yield` as the last
        statement of `try` (no empty `.catch` spans).
      - A `yield` in an `except` block, followed by code after the
        handler, and a bare `raise` after a `yield` inside `except`.
      - Anonymous `except:` and `except ValueError:` handlers with a
        later `yield`; named handlers with `as e`.
      - Two `except` blocks with the same variable name and *different*
        exception types, and `except ... as e` shadowing an earlier
        local or parameter `e` of another type.
      - Nested `try`/`except`, `try`/`except`/`else`, `break`/`continue`/
        `return` after a `yield` inside `try`/`finally`, and `with`
        around a `try` (and around a `yield`) proving cleanup runs once
        on exit, not on pause.
      - Uncaught exception inside a generator exhausting it: catch the
        first exception from `next()`, then iterate the same generator
        and confirm it yields nothing and stops (CPython and JVM).
      - Locals assigned inside the body remain usable after the block,
        and a local first assigned in `try` has its default on an
        exception path.
- [ ] Add compile and rejection tests to
      `tests/test_cli_compile_generator.py`:
      - Accepted descriptor reuse: same `e` name with different types,
        shadowed parameter/local `e`, named and anonymous handlers,
        multiple yields with fields spilled and reloaded.
      - Rejected `yield` in `finally` in an ordinary generator,
        async generator, and `@contextmanager` function, with
        `yield in finally is not supported`; include nested `if`, `for`,
        and `try` inside the final body. Confirm a `@contextmanager` with
        `yield` in `try` and cleanup in `finally` still compiles.
      - State isolation: a generator method after a method that reassigns
        `x` must accept an effectively-final captured `x`; a generator
        method that reassigns `x` before a lambda capture must reject it;
        the same checks for `@contextmanager`; a generator method with a
        valid lambda capture still works.
      - State-machine assertions: `$state = -1` is emitted before
        `lookupswitch` with the fetched state still on the stack; no
        `.catch` span includes the state dispatch or resume reload; no
        zero-length `.catch` span exists for back-to-back yields or a
        trailing `yield`.
- [ ] Add matching async generator cases to
      `tests/test_async_generators.py`: `try`/`except` with a `yield` in
      `try`, in `except`, and after the block; exception before and
      after a pause; uncaught exception exhausts a subsequent `anext()`;
      handler-name reuse; and the `yield` in `finally` rejection.
      Update `_REJECTED_CASES` messages only for the intentional new
      rejection.

## Phase 2 — The repair

- [ ] In `_compile_generator_body` (`Py2APK/compiler_j/generators.py`),
      save, reset, and restore `self.non_final_locals`,
      `self.regions`, `self.loops`, `self.handlers`,
      `self.mutable_lists`, `self.field_list_ids`, and
      `self.local_hints`. Set `self.non_final_locals =
      _non_final_names(node)`, start loop/handler/region stacks as `[]`,
      and start list/hint state fresh before compiling the body.
      Do the same save/reset/restore in `_context_body` and ensure
      special generator/context methods use their own
      `_non_final_names(node)`. Keep the old resets defensive for future
      nested lowering; do not add an impossible nested-generator test.
- [ ] Mark the generator exhausted before state dispatch. In
      `_compile_generator_body`, emit the state read, then
      `aload_0; iconst_m1; putfield internal/$state I`, then
      `lookupswitch`, so the fetched state stays on the stack and any
      exception leaves `$state = -1`. Keep each `yield` writing its next
      state. Verify sync `next()` and async `anext()` stop after an
      uncaught exception.
- [ ] Replace name-keyed generator spill fields with slot-based fields.
      In `_compile_generator_body` and `_track_generator_local`, keep a
      mapping from local slot to `(field_name, descriptor)`. Use the
      plain name for the first slot of a name and `name$slot` for later
      slots with the same name; include captures and active handler
      names, including synthetic names. Return all allocated class field
      declarations in stable order. In `_spill_generator_fields` and
      `_reload_generator_fields`, iterate only active locals in
      `self.locals` that have a field, never `$` compiler temporaries or
      popped handler names. Test same-name different descriptors,
      shadowed parameters, and bare `raise` after a resume.
- [ ] Add a span-splitting helper in
      `Py2APK/compiler_j/exceptions.py` for generator pauses. End every
      open region's current `.catch` span before the yield's `areturn`
      and before `resume:`; reload generator fields outside all spans;
      then start a fresh span for every active region before resumed
      user code. Do **not** call `_leaving` or `region.cleanup()`: a
      pause must not run `finally` or `__exit__`. Skip empty spans so a
      trailing `yield` and back-to-back yields emit no zero-length
      `.catch` range. Preserve unique labels and nested region order.
      Use it in `_emit_yield` around the `areturn`, `resume:` label, and
      `_reload_generator_fields()`.
- [ ] Reject `yield` inside any `ast.Try.finalbody` in
      `_reject_bad_yields` with
      `yield in finally is not supported` at the `yield` location.
      Walk nested `if`, `for`, `while`, `with`, and `try` bodies in the
      finalbody, but do not attribute a nested lambda's yield (already
      rejected) or a nested definition to this generator. Call the
      checker from ordinary generator compilation, async generator
      compilation, and `_compile_context_method` / context-body
      splitting. Keep `@contextmanager` with `yield` in `try` and cleanup
      in `finally` working.
- [ ] Verify `_define_born` still initializes locals assigned only
      inside a `try` body, and that `return`, `break`, and `continue`
      after a pause run `finally` or `with` cleanup exactly once.
- [ ] Touch nothing under `Py2APK/stdlib`; no cache rebuild is needed
      for this goal.

## Phase 3 — Verification

- [ ] Run the mandatory JVM verification tests:
      `tests/test_pythonic_types.py` (runs `tests/idioms/generator_try.py`
      against CPython and the JVM with `-Xverify:all`),
      `tests/test_cli_compile_generator.py`,
      `tests/test_async_generators.py`, and `tests/test_try_exits.py`.
      Use the repository helpers (`_compile_helpers`,
      `_compile_and_assemble`, `_find_jvm_tools`) so JDK/Jasmin skips
      stay explicit and never silently pass.
- [ ] If a cached R8/D8 JAR exists under `~/.cache/py2apk` (for example
      an `r8*.jar` with `com.android.tools.r8.D8`), run D8 on the
      compiled classes of `tests/idioms/generator_try.py` and the async
      generator tests. Record the command and result, or record
      `D8: not available`; do not download JARs or add a dependency.
- [ ] Update `docs/covered.md` and `docs/not-covered.md`: document
      `try`/`except`/`finally` in sync and async generators, exception
      exhaustion, anonymous and reused handler names, `yield` in
      `finally` rejection in all three generator forms, and the
      unsupported nested definitions/generator-expression cases. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`,
      `python3 -m unittest discover -s tests -v`, and
      `ripwire . --quality-delta --legend=compact`; fix all failures.
- [ ] Record a `sila lesson` for each repaired fault (or one `case`
      for the slot/span mechanism). Run `sila facts verify`, and record
      the exit code and violation delta. Write
      `goals/generator-try-except/evidence.md` with `Verdict: PASS` on
      its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 4 — Closure

- [ ] Check all completed tasks in `goals/generator-try-except/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/generator-try-except/goal.md)` under `fix:`.
- [ ] Certify: `sila goals certify generator-try-except --evidence=goals/generator-try-except/evidence.md`,
      or `sila goals audit generator-try-except`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
