# Facts: Mutate lists in place for `a += b` instead of rebinding

## Measured

2026-12-22, commit `98ca567`, discovered during the `typed-rewrites`
multi-model critique:
- `a = [1]; b = a; a += [2]; print(b)` prints `[1]` on the JVM instead
  of `[1, 2]` on CPython.

## Current State

- `_augmented_assign` (`Py2APK/compiler_j/module.py:453`) and
  `lower_aug_assign` (`Py2APK/compiler_j/passes/statements.py:225`)
  lower `a += b` to `a = a + b`, creating a new list and rebinding `a`.
- Fixed-array local lists (`[I`) cannot grow in place; `_classify_lists`
  (`Py2APK/compiler_j/collections.py:775`) must classify `+=`-mutated
  local lists as `ArrayList`.

## Constraints

- `b = a; a += [2]` mutates `a` in place so `b` sees `[1, 2]` (matching
  CPython), including for list fields (`t.items += [2]`) and `a += a`.
- Fixed-array parameters that cannot grow in place give a clear error at
  the user's line.
- No new dependency.
