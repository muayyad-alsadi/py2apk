# Facts: Support set comparison operators `<=`, `<`, `>=`, `>`

## Measured

2026-12-22, commit `98ca567`, discovered during the `typed-rewrites`
multi-model critique:
- `a <= b`, `a < b`, `a >= b`, and `a > b` on sets fail to compile
  today.

## Current State

- `Py2APK/compiler_j/compare.py` handles numeric, string, and equality
  comparisons, but does not handle subset/superset operators on
  `_HASH_SET`.

## Constraints

- `a <= b`, `a < b`, `a >= b`, and `a > b` on sets match CPython
  (including equal sets, strict subsets/supersets, and empty sets).
- Chained set comparisons (`a < b <= c`) work or match existing chain
  rules.
- No new dependency.
