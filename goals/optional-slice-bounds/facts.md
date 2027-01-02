# Facts: Fix runtime None slice bounds (a[:n] where n is int | None)

## Current State (Verified)

- `_slice_store` (`Py2APK/compiler_j/collections.py:240`) and slice read
  lowering require primitive `I` bounds and pass a static `has_start` /
  `has_stop` flag (`iconst_0` / `iconst_1`).
- Passing a variable `n: int | None` that is `None` at runtime into
  `xs[:n]`, `xs[n:]`, `xs[::n]`, or `xs[:n] = rhs` crashes (unboxes
  `null` or fails typecheck).

## Design & Constraints

- When a slice bound has boxed `Integer` / `int | None` type, emit a
  runtime null check that sets `present = 0` when `null` and unboxes to
  `int` with `present = 1` when non-null.
- Keep zero overhead for primitive `int` bounds and literal omitted
  bounds.

## Git Pin Points
- goal claimed: `09af3e8`
- goal first verification passed: `2ee89a1`
- goal last verification passed: `2ee89a1`
