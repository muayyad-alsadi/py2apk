# Facts: Repair `try`/`except` in a generator

## Measured

2026-12-20, OpenJDK 25.0.5.1. The first table was measured at commit
`a84d388`; the added rows and state checks were rechecked at `294e307`.
Each program was compiled, run, and compared with CPython.

| Program | Result now |
|---|---|
| The last `yield` is in `try`, and an `except` follows | Compiles. Then `VerifyError` when it runs |
| The same, in an async generator | Compiles. Then `VerifyError` |
| A `yield` in `except` | `KeyError` in the compiler |
| A `yield` in `try`, and one more `yield` after the block | `KeyError` |
| A `yield` after a `try`/`except` that has no `yield` in it | `KeyError` |
| A `try`/`except` in a loop, and the `yield` outside of it | `KeyError` |
| `except ValueError as e` with a `yield` in the block | `KeyError: 'e'` |
| An anonymous `except:` or `except ValueError:` handler, then a later `yield` | `KeyError: 'py2apk_for_exc_N'` |
| `except ValueError as e`, then `except Error as e` (different types) | Compile error: `cannot change local 'e' from Ljava/lang/IllegalArgumentException; to Lpy2apk/Error;` |
| `except ValueError as e` shadowing a parameter or earlier local `e: int` | Compile error: `cannot change local 'e' from I to Ljava/lang/IllegalArgumentException;` |
| `try`/`finally` with a `yield` in `try` | works (when no captured parameter is uninitialized on resume) |
| `try`/`except` around a full loop, with nothing after it | works |
| A `yield` in `finally` (ordinary generator or async generator) | refused: `yield is only supported in a generator method` |
| A `yield` in `finally` of `@contextmanager` | refused: `contextmanager yield must be a statement` |
| A generator method after another method reassigns `x`, then the generator captures effectively-final `x` in a lambda | Wrongly refused: `captured local 'x' is reassigned; only effectively final locals can be captured` |
| A generator method reassigns `x` and captures `x` in a lambda, after a method with no reassigned `x` | Wrongly compiles |
| The same lambda-capture checks for `@contextmanager` | The stale state from the prior method is also used |

So the `yield` does not have to be in the `try`. One `except` before a
`yield` is enough. The `VerifyError` is the worse fault, because the
compiler says nothing.

## The causes

Found by reading `Py2APK/compiler_j/exceptions.py`,
`Py2APK/compiler_j/generators.py`, and the Jasmin output.

1. **`KeyError` on popped handler names.** `_emit_handler` in
   `Py2APK/compiler_j/exceptions.py` removes the caught error name from
   `self.locals` after the handler, but the name stays in
   `self.generator_fields`. This includes a named `except ... as e` and
   the synthetic `py2apk_for_exc_N` name of an anonymous handler. The
   next `yield` calls `_spill_generator_fields` in
   `Py2APK/compiler_j/generators.py`, which iterates over all of
   `self.generator_fields` and crashes with `KeyError`.
   *Repair*: spill and reload only locals that are currently present in
   `self.locals` and that have a spill field. Include the active handler
   name, including synthetic names, so a bare `raise` works after a
   pause. Skip compiler temporaries such as `$yield` and `$uN`.
2. **Field descriptor collision on reused names.**
   `self.generator_fields` is keyed only by variable name. Two `except`
   blocks using the same name with different types (`except ValueError
   as e` and `except Error as e`), or `except ... as e` shadowing an
   earlier local or parameter `e` of another type, hit
   `_set_mapped_element` and stop the compiler with
   `cannot change local 'e' from ... to ...`. If the descriptor is the
   same, the old field is reused while slot and descriptor bookkeeping
   can drift.
   *Repair*: map spill fields per local slot, not per name. Keep the
   plain `name` for the first slot and use `name$slot` for a later slot
   with the same name. Store each slot's field name and descriptor.
   Declare every allocated field in the synthetic generator class in a
   stable order. Spill and reload only active locals that have a field.
   Verify field descriptors in `putfield` and `getfield` always match.
3. **`VerifyError` on resume inside a protected range.**
   `_define_born` skips `captures` (parameters), so parameters are only
   loaded at `start_label` or at `resume:`. When `resume:` is inside a
   `.catch` range, the JVM verifier sees an exception path to the
   handler before parameters are loaded into local slots. The state
   dispatch and the resume reload must stay outside every user
   protected range; the resumed user code must be inside a fresh range.
   *Repair*: add a dedicated span-splitting helper (NOT `_leaving`,
   because `_leaving` runs `region.cleanup()` for `finally` and `with`).
   End every open region's current `.catch` span before the yield's
   `areturn` and before `resume:`, reload fields outside all spans, then
   reopen every active region with a new span start before resumed user
   code. Handle zero-instruction segments (yield as the last statement
   of `try`, back-to-back yields) by not emitting zero-length `.catch`
   ranges. Emit new start labels for nested regions in outer-to-inner
   order, and preserve unique labels across multiple yields.
4. **`yield` in `finally`.** `_try_statement` and `_leaving` emit
   `finally` multiple times (normal path, `catchall` rethrow, and each
   early exit), while `_compile_generator_body` counts each AST `yield`
   once. Supporting `yield` in `finally` cleanly would require
   duplicating state IDs and spilling pending exceptions and return
   values. `@contextmanager` also splits the body before compilation and
   does not call `_reject_bad_yields`, so `yield` in its `finally` gives
   an unrelated error today.
   *Repair*: walk each `ast.Try.finalbody` in `_reject_bad_yields` with
   the yield node's source location and raise
   `yield in finally is not supported`. Check all scopes of the
   generator body, including nested `if`, `for`, `with`, and `try`
   blocks, while not treating a nested `Lambda` yield (already rejected)
   or a nested definition as this generator's yield. Call the checker
   for ordinary generators, async generators, and `@contextmanager`
   functions. Keep `@contextmanager` with `yield` in `try` and cleanup in
   `finally` valid.
5. **Uncaught exceptions do not exhaust the generator.**
   `_compile_generator_body` only sets `$state = -1` at
   `_emit_generator_stop`. If an uncaught exception escapes `next()`,
   `$state` stays at `0` or the last `yield` state, so a later `next()`
   re-runs the generator instead of stopping. Async generators already
   set `$state = -1` in their `run()` catch handler, but the shared
   state-machine body must do it too.
   *Repair*: after `aload_0; getfield internal/$state I`, and before
   `lookupswitch`, emit `aload_0; iconst_m1; putfield
   internal/$state I` while the fetched state stays on the stack. Each
   `yield` still writes its next state. Any exception then leaves
   `$state = -1`; the next call jumps to the default stop path and
   throws `java.util.NoSuchElementException`. Verify stack shapes with
   the JVM verifier.
6. **Generator-body compiler state leaks and stale lambda capture
   state.** `_compile_generator_body` does not save, reset, or restore
   `self.regions`, `self.loops`, `self.handlers`, `self.non_final_locals`,
   `self.mutable_lists`, `self.field_list_ids`, and `self.local_hints`.
   Nested generator definitions cannot currently be written: nested
   `FunctionDef` and `ClassDef` are rejected, generator expressions as
   values are rejected, and nested async definitions are rejected. So
   the old nested-generator test idea is not reachable. The real
   observable bug is stale `non_final_locals`: `_compile_special_method`
   dispatches generator, async generator, and context manager methods
   before `_compile_method` sets `self.non_final_locals =
   _non_final_names(node)`. The body therefore reads the previous
   method's reassigned names. This falsely rejects valid captures and
   falsely accepts invalid captures, as the table shows. `_classify_lists`
   also overwrites list classification state without restoring it.
   *Repair*: add all of those fields to the saved state in
   `_compile_generator_body` and `_context_body`, set
   `self.non_final_locals = _non_final_names(node)`, start with `[]` for
   loop, handler, and region stacks, fresh sets/dicts for list state and
   hints, and restore every field in `finally`. This is also safe
   isolation for future nested lowering.

## Constraints

- Python removes the name of the error after the handler. This must stay.
- A `yield` inside `try`/`finally` or `with` MUST NOT run cleanup when
  pausing; cleanup runs only when leaving the block.
- A `yield` in `finally` is rejected in ordinary generators, async
  generators, and `@contextmanager` functions with the message
  `yield in finally is not supported`. A `@contextmanager` with `yield`
  in the `try` body and cleanup in `finally` stays valid.
- D8 and the JVM verifier must both accept every generated class. The
  test suite enforces the JVM verifier with `-Xverify:all`; D8 is an
  optional manual check when a cached R8/D8 JAR is present, not a new
  dependency.
- `return`, `break`, and `continue` in a `try` with `finally` must still
  run the cleanup (`tests/test_try_exits.py`). Add generator versions
  with a pause before the early exit.
- Locals first assigned inside a `try` body must have safe defaults on
  handler paths, as `_define_born` provides. Do not break generator
  region defaults (`_assert_region_default` tests).
- `tests/test_pythonic_types.py` runs every `tests/idioms/*.py` file on
  the JVM and CPython. `tests/idioms/generator_try.py` MUST define
  `def main(args: list[str]) -> None:` and use only the supported subset.
  It must not import Java classes or rely on JVM-only names.
- `just check` (`ty`) and `just lint` (`ruff`) MUST stay green.
- Do not add dependencies, change `async-suspend`, or implement
  `send`/`throw`/`close` of a generator.

## Non-Goals

- `await` as a pause (`async-suspend`).
- `yield` inside a `finally` block (explicitly rejected).
- `yield` expressions that receive a sent value, `yield from`, and
  `send`, `throw`, and `close` of a generator. `yield` expressions are
  already rejected as `yield expressions are unsupported`.
- Nested `FunctionDef`, `ClassDef`, nested async definitions, and
  generator expressions as values. These stay rejected.
- Downloading or requiring D8/R8 in unit tests.

## Git Pin Points
- goal created: `a84d388`
- plan revised: `294e307`
