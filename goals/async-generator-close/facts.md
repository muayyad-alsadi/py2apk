# Facts: Support async generator `aclose()`, `async for` break cleanup, and `contextlib.aclosing`

## Measured

2026-12-24, deferred from `async-with` and `generator-close`:
- Async generators have no `aclose()` method.
- Breaking early from `async for x in agen():` does not close the async
  generator or run its active `finally` / `async with` cleanup.
- `contextlib.aclosing` is not implemented.

## Constraints

- Depends on `generator-close` (reuse its injection-slot cleanup model for
  async generator state machines).
- Follow the same CPython rule as sync `generator-close`: `async for` closes
  a temporary async generator on early break, while a named async generator
  stays open until `await agen.aclose()` or `async with contextlib.aclosing(agen):`.
- Output matches CPython on `tests/idioms/async_generator_close.py`.
- No new dependency.

## Git Pin Points
- goal created: `870133d`
