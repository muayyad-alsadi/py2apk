# Facts: Repair `try`/`except` in a generator

## Measured

2026-12-20, OpenJDK 25.0.5.1 (initial table at `a84d388`, state checks
at `294e307`, re-verified after `ast-passes` at `ba98199` on
2026-12-22). Each program was compiled, run, and compared with CPython.

| Program | Result now |
|---|---|
| The last `yield` is in `try`, and an `except` follows | Compiles. Then `VerifyError` when it runs |
| The same, in an async generator | Compiles. Then `VerifyError` |
| `try`/`finally`, `with`, or `contextlib.suppress` with a `yield` in a generator that has any parameter | Compiles. Then `VerifyError` when it runs |
| A `yield` in `except` | `KeyError` in the compiler |
| A `yield` in `try`, and one more `yield` after the block | `KeyError` |
| A `yield` after a `try`/`except` that has no `yield` in it | `KeyError` |
| A `try`/`except` in a loop, and the `yield` outside of it | `KeyError` |
| `yield from` inside `try` in a sync generator (lowered by `ast-passes`) | `KeyError` |
| `except ValueError as e` with a `yield` in the block | `KeyError: 'e'` |
| An anonymous `except:` or `except ValueError:` handler, then a later `yield` | `KeyError: 'py2apk_for_exc_N'` |
| `except ValueError as e`, then `except KeyError as e` (different types) | Compile error: `cannot change local 'e' from ... to ...` |
| `except ValueError as e` shadowing a parameter or earlier local `e: int` | Compile error: `cannot change local 'e' from I to Ljava/lang/IllegalArgumentException;` |
| Local first assigned after `yield` in a `while` loop (`if i == 0: x = 5`) | Compiles, prints wrong output (`x 5`, `x 0`, `x 0` instead of `x 5` three times) |
| `try`/`except` around a full loop, with nothing after it | works |
| A `yield` in `finally` (ordinary generator or async generator) | refused: `yield is only supported in a generator method` |
| A `yield` in `finally` of `@contextmanager` (only yield) | refused: `contextmanager yield must be a statement` |
| A `yield` in `try` and a second `yield` in `finally` of `@contextmanager` | refused: `contextmanager needs one yield` |
| A generator method after another method reassigns `x`, then the generator captures effectively-final `x` in a lambda | Wrongly refused: `captured local 'x' is reassigned; only effectively final locals can be captured` |
| A generator method reassigns `x` and captures `x` in a lambda, after a method with no reassigned `x` | Wrongly compiles |
| The same lambda-capture checks for `@contextmanager` | The stale state from the prior method is also used |

So the `yield` does not have to be in the `try`. One `except` before a
`yield` is enough. The `VerifyError` and silent wrong output in loops
are worse than `KeyError`, because the compiler says nothing.

## The causes

Found by reading `Py2APK/compiler_j/base.py`,
`Py2APK/compiler_j/exceptions.py`, `Py2APK/compiler_j/generators.py`,
`Py2APK/compiler_j/module.py`, and the Jasmin output.

1. **`KeyError` on popped handler names and missed loop-local spills.**
   `_emit_handler` in `Py2APK/compiler_j/exceptions.py` removes the
   caught error name from `self.locals` after the handler, but the name
   stays in `self.generator_fields`. `_spill_generator_fields` iterates
   all of `self.generator_fields` and crashes with `KeyError`.
   Conversely, spilling only currently active locals misses two valid
   Python cases: (a) a local first assigned *after* a `yield` inside a
   loop, and (b) an older local `e` shadowed by `except ... as e` inside
   a loop. Also, `_emit_rethrow` (`exceptions.py:197`) does not pop its
   synthetic `py2apk_for_exc_N` local after `athrow`.
   *Repair*: record spill points at each `yield` and emit spills for
   **every** allocated generator slot after the body finishes compiling
   (when all slots are known). Also pop `caught` after `athrow` in
   `_emit_rethrow` for clean local state.
2. **Field descriptor collision on reused names.**
   `self.generator_fields` (`base.py:243`, updated in
   `_track_generator_local` at `module.py:1945`) is keyed only by
   variable name. Reusing `e` with a different type in another `except`
   or shadowing a parameter/local `e` crashes with
   `cannot change local 'e' from ... to ...`. Also,
   `_track_generator_local` currently skips `$`-prefixed names from
   `ast-passes`.
   *Repair*: map spill fields per local slot: `slot -> (field_name,
   descriptor)`. Keep plain `name` for the first slot of a name and
   `name$slot` for later slots with the same name. Do not allocate a new
   field when the same slot is stored again. Include captures, handler
   names (named and synthetic), and `$`-prefixed compiler locals
   (excluding `$yield`). Declare every allocated field in stable slot
   order.
3. **`VerifyError` on resume inside a protected range.**
   `_define_born` skips `captures` (parameters), so parameters are only
   loaded at `start_label` or at `resume:`. When `resume:` is inside a
   `.catch` range, the JVM verifier sees an exception edge to the
   handler before parameters (or other slots) are initialized.
   *Repair*: load **all** generator fields once at method entry,
   **before** `lookupswitch` and **outside** every `.catch` range.
   Because JVM fields default to `0` or `null`, every local slot is
   initialized with its exact descriptor on every path into every
   handler. `resume:` labels need no reload, no `.catch` span-splitting
   helper is needed in `exceptions.py`, and `_define_born` can be
   skipped in generators (which also avoids resetting loop-carried
   locals). Verified on a scratch prototype against OpenJDK `-Xverify:all`
   and D8 9.4.24.
4. **`yield` in `finally`.** `_try_statement` and `_leaving` emit
   `finally` multiple times (normal path, `catchall` rethrow, and each
   early exit), while `_compile_generator_body` counts each AST `yield`
   once. `@contextmanager` splits the body in
   `_split_context_body` (`generators.py:575`) before calling
   `_reject_bad_yields`, so
   `yield` in `finally` produces `contextmanager yield must be a
   statement` or `contextmanager needs one yield`.
   *Repair*: walk each `ast.Try.finalbody` in `_reject_bad_yields` and
   raise `yield in finally is not supported` at the `yield` location.
   Walk nested `if`, `for`, `while`, `with`, and `try` bodies in the
   finalbody, without attributing a nested `Lambda` or nested definition.
   Call `_reject_bad_yields` for ordinary generators, async generators,
   and at the top of `_compile_context_generator` (`generators.py:505`)
   **before** `_split_context_body`. Keep `@contextmanager` with `yield`
   in `try` and cleanup in `finally` valid.
5. **Uncaught exceptions do not exhaust the generator.**
   `_compile_generator_body` only sets `$state = -1` at
   `_emit_generator_stop`. If an uncaught exception escapes `next()`,
   `$state` stays at `0` or the last `yield` state, so `hasNext()`
   (`generators.py:908`) stays `True` and a later `next()` re-runs the
   generator.
   *Repair*: after `aload_0; getfield internal/$state I`, and before
   `lookupswitch`, emit `aload_0; iconst_m1; putfield
   internal/$state I` while the fetched state stays on the stack. Each
   `yield` still writes its next state before `areturn`. Any exception
   leaves `$state = -1`; `hasNext()` becomes `False` and a direct
   `next()` throws `java.util.NoSuchElementException`.
6. **Generator-body and `@contextmanager` compiler state leaks.**
   `_compile_generator_body` does not save, reset, or restore
   `self.regions`, `self.loops`, `self.handlers`, `self.non_final_locals`,
   `self.mutable_lists`, `self.field_list_ids`, and `self.local_hints`.
   `_context_body` (`generators.py:622`) saves `loops`/`handlers`/
   `regions`, but has no `node` argument and does not save/reset
   `non_final_locals`, `mutable_lists`, `field_list_ids`, or
   `local_hints`. `_compile_special_method` (`module.py:1574`)
   dispatches generator, async generator, and context manager methods
   before `_compile_method` sets `self.non_final_locals =
   _non_final_names(node)`.
   *Repair*: save, set (`_non_final_names(node)`), and restore
   `self.non_final_locals` in `_compile_generator_body` and
   `_compile_context_generator` (or once in `_compile_special_method`),
   and save/reset/restore `regions`, `loops`, `handlers`,
   `mutable_lists`, `field_list_ids`, and `local_hints` in
   `_compile_generator_body` and `_context_body` inside `try`/`finally`.

## Constraints

- Python removes the name of the error after the handler. This must stay.
- A `yield` inside `try`/`finally` or `with` MUST NOT run cleanup when
  pausing; cleanup runs only when leaving the block.
- A `yield` in `finally` is rejected in ordinary generators, async
  generators, and `@contextmanager` functions with
  `yield in finally is not supported`. A `@contextmanager` with `yield`
  in `try` and cleanup in `finally` stays valid.
- D8 and the JVM verifier must both accept every generated class. The
  test suite enforces the JVM verifier with `-Xverify:all`; D8 runs
  when a cached R8/D8 JAR is present and skips cleanly otherwise.
- `return`, `break`, and `continue` in a `try` with `finally` must still
  run cleanup once on exit (`tests/test_try_exits.py`, plus generator
  pause-before-exit cases in `tests/idioms/generator_try.py`).
- `tests/test_pythonic_types.py` runs every `tests/idioms/*.py` file on
  the JVM and CPython. `tests/idioms/generator_try.py` MUST define
  `def main(args: list[str]) -> None:`, contain only runnable cases
  (no compile-only rejections, no Java imports, no `next(it)` builtin,
  and no consumer-`break` out of a `try`/`finally` generator).
- `just jasmin-diff` confirms only generator and context-manager classes
  change.
- `just check` (`ty`) and `just lint` (`ruff`) MUST stay green.
- Do not add dependencies, change `async-suspend`, or implement
  `send`/`throw`/`close` of a generator.

## Non-Goals

- `await` as a pause (`async-suspend`).
- `yield` inside a `finally` block (explicitly rejected).
- `yield` expressions that receive a sent value, and `send`, `throw`,
  and `close` of a generator (`close()` and consumer early-break cleanup
  are tracked in [generator-close](../generator-close/goal.md)).
- Fixing `_run_body` resetting `try`-born locals across loop iterations
  in *ordinary* (non-generator) functions: tracked in
  [try-loop-local-reset](../try-loop-local-reset/goal.md).
- Nested `FunctionDef`, `ClassDef`, nested async definitions, and
  generator expressions as values. These stay rejected.
- Downloading or requiring D8/R8 in unit tests.

## Git Pin Points
- goal created: `a84d388`
- goal claimed: `0dd1647`
- goal first verification passed: `a982b82`
- goal last verification passed: `a982b82`
