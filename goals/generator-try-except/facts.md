# Facts: Repair `try`/`except` in a generator

## Measured

2026-12-20, commit `a84d388`, OpenJDK 25.0.5.1. Each program was compiled,
run, and compared with CPython.

| Program | Result now |
|---|---|
| The last `yield` is in `try`, and an `except` follows | Compiles. Then `VerifyError` when it runs |
| The same, in an async generator | Compiles. Then `VerifyError` |
| A `yield` in `except` | `KeyError` in the compiler |
| A `yield` in `try`, and one more `yield` after the block | `KeyError` |
| A `yield` after a `try`/`except` that has no `yield` in it | `KeyError` |
| A `try`/`except` in a loop, and the `yield` outside of it | `KeyError` |
| `except ValueError as e` with a `yield` in the block | `KeyError: 'e'` |
| `try`/`finally` with a `yield` in `try` | works |
| `try`/`except` around a full loop, with nothing after it | works |
| A `yield` in `finally` | refused: `yield is only supported in a generator method` |

So the `yield` does not have to be in the `try`. One `except` before a
`yield` is enough. The `VerifyError` is the worse fault, because the
compiler says nothing.

## The causes

Found by reading the code and the Jasmin output. The repairs below are not
tested.

1. **`KeyError`.** `_emit_handler` in `Py2APK/compiler_j/exceptions.py`
   removes the name of the caught error from `self.locals` after the
   handler. The name stays in `self.generator_fields`. The next `yield`
   saves each name in `generator_fields`, and does not find this one
   (`_spill_generator_fields` in `Py2APK/compiler_j/generators.py`).
   Repair: save and load only names that are in use at this `yield`.
2. **`VerifyError`.** After a pause, the code jumps into the middle of the
   `try` and loads the locals there. The JVM verifier sees that an error
   could go to the handler before the parameters are loaded. Repair: put
   the load outside of the protected range. `_leaving` in
   `exceptions.py` already closes and opens a range in this way.
3. **`yield` in `finally`.** The compiler writes a `finally` block one time
   for each way out, but it counts each `yield` one time. So it has too few
   labels, and the message is wrong.

## Constraints

- Python removes the name of the error after the handler. This must stay.
- D8 and the JVM verifier must both accept the method.
- `return`, `break`, and `continue` in a `try` with `finally` must still
  run the cleanup (`tests/test_try_exits.py`).

## Non-Goals

- `await` as a pause (`async-suspend`).
- `send`, `throw`, and `close` of a generator.

## Git Pin Points
- goal created: `a84d388`
