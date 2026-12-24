# Facts: Warn at compile time when a conditionally born local may be unassigned

## Measured

2026-12-24, deferred from the `try-loop-local-reset` multi-model critique:
- Locals first assigned inside conditional blocks (`try`, `except`, `else`,
  `finally`, `if`, `for`/`while`) are default-initialized to `0`/`None` at
  method entry so the JVM verifier accepts the bytecode.
- Reading such a local on a path where it was never assigned silently produces
  `0`/`None` on the JVM instead of raising `UnboundLocalError` as CPython does.

## Constraints

- Depends on `try-loop-local-reset`.
- Emit a clear compile-time warning (not a hard error for valid programs) when
  a conditionally born local is read along a path that may not have assigned
  it.
- No false positives on locals assigned in all branches or before the block.
- No new dependency.

## Git Pin Points
- goal created: `870133d`
