# Facts: Support sync generator `close()` and temporary-generator loop cleanup

## Measured

2026-12-24, OpenJDK 25.0.5.1 + CPython 3.15.3 (13-part prototype
verified with `-Xverify:all` and D8):
- `g.close()` fails at compile time today:
  `unknown method signature <owner>.close`.
- `g = gen(); for x in g: break; for x in g: ...` yields `2, 3` on both
  CPython and the JVM today. CPython's `for` does **not** call `close()`
  on a named generator; it only closes a *temporary* generator whose
  refcount drops to zero.
- `yield from g` **does** close a named `g` when the outer generator
  closes.
- On an implicit close (consumer `break`), CPython logs cleanup errors
  to stderr and continues; explicit `close()` propagates the error.
- `_emit_for_caught` (`Py2APK/compiler_j/loops.py:354`) also serves
  `async for`, so loop-close logic must guard against `async for`.
- `KeyError` and `StopIteration` share `java.util.NoSuchElementException`
  today, so `close()` must NOT catch `NoSuchElementException` as normal
  exhaustion (otherwise it hides a `KeyError` raised inside `finally`).

## Current State

- `generator-try-except` (Seq #20) is implemented. All generator fields
  are reloaded before `lookupswitch` (`generators.py:792`), and `resume:`
  labels already sit inside all `.catch` ranges.
- `_generator_method` (`Py2APK/compiler_j/generators.py:1047`) currently
  resolves only `next` and `hasNext`.
- `contextlib.closing` (`Py2APK/stdlib/contextlib.py:15`) accepts
  `AutoCloseable` and calls `.close()`.
- `lower_yield_from` (`Py2APK/compiler_j/passes/calls.py:78`) lowers
  `yield from` to `ast.For`.
- `next(g)` builtin is still unsupported (`builtin-next`), so idioms use
  `for` loops with `break` to step generators.

## Which loops auto-close on early exit (`break`, `return`, exception)

| Loop source (decided after `_iterated_call`) | Auto-close? |
|---|---|
| Direct call to a generator function (including inside `enumerate(...)`) | Yes |
| `for x in bag` where `Bag.__iter__` is a generator (even if `bag` is a name) | Yes |
| Named generator variable, field, or stored-generator getter | No (CPython parity) |
| `yield from <anything>` (when outer generator closes) | Yes (marked by `lower_yield_from`) |
| `async for x in agen():` (temporary async generator) | Yes (`await agen.aclose()`) |
| `async for x in named_agen:` (named async generator) | No (CPython parity) |
| `range(...)` | Never |

## Lowering design (prototyped on JVM + D8)

1. Add `py2apk/GeneratorExit` extending `java/lang/Throwable` (or
   `Error`, NOT `Exception`, so `except Exception` does not catch it).
2. Add a `$inject` field (`Throwable`) on sync generator classes. After
   each `resume:` label (already inside all `.catch` ranges), if
   `$inject` is non-null, clear it and `athrow` it. Existing `finally`,
   `with`, nested-loop, `except BaseException`, bare `except`, and
   `except GeneratorExit` handlers run automatically with zero duplicated
   cleanup blocks.
3. In `close()V`: if `$state <= 0` (state `0` never started, or `-1`
   exhausted/closed), set `$state = -1` and return without running body
   or `finally`. Otherwise set `$inject = GeneratorExit()` and step the
   generator, using a dedicated close-completion signal (NOT
   `NoSuchElementException`).
4. If the generator yields a new value during `close()`, raise
   `RuntimeError("generator ignored GeneratorExit")`.
5. Implement `java/lang/AutoCloseable` on sync generator classes, wire
   `close()` in `_generator_method`, and support `.close()` on
   `Iterator[T]` / `Generator[T, None, None]` via an `AutoCloseable`
   checked-cast helper.
6. In `_emit_for_caught`: for auto-closing sync loops (and temporary
   `async for` loops), open a cleanup region *before*
   `self.loops.append` (covering `return` and exceptions, while
   `continue` stays inside), and close at the `break` label after
   `orelse`. Use a helper that logs errors to stderr on implicit close
   and continues.
7. Separate `KeyError` from `StopIteration` in `exceptions.py`,
   `generators.py`, `loops.py`, and `Py2APK/stdlib/py2apk.py` so a
   `KeyError` raised inside a generator propagates out of `for` /
   `async for` / `list(gen())` instead of ending iteration silently.
8. Emit `gen.throw(exc)` reusing the `$inject` slot: if caught and the
   generator yields, return the yielded value; if it returns/exits,
   raise `StopIteration`; if uncaught, propagate `exc`; on state `0` or
   `-1`, raise `exc` immediately without entering the body.
9. Emit `aclose()` on async generator classes using the same `$inject`
   + `GeneratorExit` mechanism, close temporary async generators on
   early exit from `async for`, and add `aclosing` in
   `Py2APK/stdlib/contextlib.py`.

## Constraints

- `close()` / `aclose()` on state `0` or `-1` is an idempotent no-op.
- Explicit `close()` / `aclose()` propagates cleanup errors (`KeyError`,
  etc.); implicit loop close logs to stderr and continues.
- `KeyError` inside a generator always propagates out of `for` /
  `async for` loops instead of ending iteration.
- `just jasmin-diff` confirms `range` loops are unchanged.
- `just check`, `just lint`, `-Xverify:all`, and optional D8 stay green.
- No new dependency.

## Non-Goals

- `gen.send(val)`, GC-time finalization of unclosed named generators,
  and `close()` from another thread.
- `islice(gen(), 1)` and `any(... for x in gen())` early-exit cleanup
  (document in `docs/not-covered.md`).

## Git Pin Points
- goal created: `0dd1647`
- goal first verification passed: `8a2b216`
- goal last verification passed: `8a2b216`
