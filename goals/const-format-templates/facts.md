# Facts: Support module-constant format templates (`FMT.format(...)` and `FMT % x`)

## Measured

2026-12-24, commit `d13c7a4`, discovered during the `text-formats`
multi-model critique:
- `FMT = "x={}"` followed by `FMT.format(1)` or `FMT % 1` is rejected
  because `text-formats` requires an inline string literal template.

## Current State

- Depends on `text-formats` (Seq #29).
- Module constants are collected as `public static final` fields unless
  reassigned or shadowed by a local or `global` binding.

## Constraints

- Resolve a module-level string constant template only when it is never
  reassigned (`global`) and not shadowed by a local or parameter in the
  current function.
- Non-constant or shadowed variables keep a clear compile error.
- No new dependency.
