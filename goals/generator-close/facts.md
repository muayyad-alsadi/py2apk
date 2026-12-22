# Facts: Support generator `close()` and consumer early-break cleanup

## Measured

2026-12-22, discovered during the `generator-try-except` multi-model
critique:
- When a consumer breaks early out of `for x in gen():`, CPython closes
  the generator and runs its active `finally` / `with` cleanup.
- On the JVM today, the generator stays paused and its `finally` /
  `with` cleanup never runs, so resources can stay open.

## Current State

- Depends on `generator-try-except` (Seq #20), which introduces the
  slot-based generator frame and `$state` exhaustion.
- Sync generators implement `java.util.Iterator` (`hasNext()`,
  `next()`) without a `close()` method or `AutoCloseable` cleanup hook.

## Constraints

- Calling `gen.close()` runs active `finally` and `__exit__` blocks from
  innermost to outermost and marks `$state = -1` (idempotent on repeated
  calls).
- Breaking early out of `for x in gen():` (when `gen` is a generator)
  triggers cleanup matching CPython.
- `just check`, `just lint`, and `-Xverify:all` stay green.
- No new dependency.
