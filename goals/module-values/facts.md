# Facts: Support non-literal module-level values and call defaults in clinit

## Measured

2026-12-24, discovered during the `call-forms` multi-model critique:
- Module-level assignments initialized by expressions or calls (such as
  `b: int = base()`) and non-literal function parameter defaults are rejected
  today because the module writer accepts only constant literals in `<clinit>`.

## Constraints

- Evaluate non-literal module-level values and parameter defaults once in
  `<clinit>`, in source order, matching CPython module import semantics.
- Existing literal module constants keep their current Jasmin output.
- No new dependency.

## Git Pin Points
- goal created: `870133d`
