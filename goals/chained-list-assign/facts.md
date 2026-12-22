# Facts: Support chained list assignment with mutation (`a = b = [1]; a.append(2)`)

## Measured

2026-12-22, commit `d15107e`, discovered during the `writer-scans`
multi-model critique:
- `a = b = [1]; a.append(2)` is refused today because the list scan does
  not classify chained assignment targets as sharing one growable
  `ArrayList`.

## Current State

- `_note_list_assignments` (`Py2APK/compiler_j/collections.py`) handles
  single-target assignments (`len(node.targets) == 1`), not multi-target
  chained assignments (`a = b = [1]`).

## Constraints

- `a = b = [1]; a.append(2); print(a, b)` compiles and prints
  `[1, 2] [1, 2]` (matching CPython — both names refer to the same
  `ArrayList`).
- No new dependency.
