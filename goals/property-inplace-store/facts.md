# Facts: Store back `@property` values on in-place augmented assignment

## Measured

2026-12-24, discovered during the `dict-merge-op` multi-model critique:
- On a `@property` target (`t.s |= x`, `t.d |= x`, `t.xs += x`), in-place
  augmented assignment mutates the getter result without calling the setter.
- When a getter returns a copy, the update is silently lost (e.g. JVM prints
  `1`, CPython prints `2`).
- A read-only `@property` (no setter) is silently accepted instead of raising
  an error as CPython does.

## Constraints

- For `@property` targets on in-place container ops (`|=`, `&=`, `-=`, `^=`,
  `+=`, `*=`), evaluate the receiver once, mutate the value in place, and
  invoke the setter with the mutated reference.
- Reject augmented assignment on a read-only `@property` with a clear compile
  error.
- Non-property field targets keep their zero-overhead in-place mutation without
  extra stores.
- No new dependency.

## Git Pin Points
- goal created: `870133d`
