# Facts: Preserve aliasing when passing an `ArrayList` to a `list` parameter

## Measured

2026-12-23, commit `ae972e3`, OpenJDK 25.0.5.1, discovered during the
`closures` multi-model critique:
- When a local list becomes an `ArrayList` (for example via `append` or
  lambda capture) and is passed to a function parameter typed `list[int]`
  that mutates an element (`xs[0] = 9` or `xs[0] += 1`), the caller's
  list does not see the write on the JVM.
- Example: `xs = [0]; xs.append(1); mutate(xs)` leaves `xs[0] == 0` on
  the JVM instead of `9` on CPython.

## Current State

- Function parameters typed `list[T]` compile as Java arrays (`[I`,
  `[Ljava/lang/String;`, etc.).
- Passing a growable `ArrayList` to a `[T` parameter converts/copies it
  into a new Java array, breaking aliasing between caller and callee.

## Constraints

- Mutating an element (`xs[0] = v`) or growing a list inside a callee
  must be visible to the caller when the caller passes an `ArrayList`
  (or clearly reject incompatible array/list parameter mutations if a
  full ABI change is scoped separately).
- Existing Java/Android interop methods expecting `String[]` / `int[]`
  must keep their exact JVM signatures.
- No new dependency.
