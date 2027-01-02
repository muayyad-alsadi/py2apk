# Facts: Support first-class runtime slice objects and tuple subscripts

## Current State (Verified)

- `docs/not-covered.md:126` lists `slice()` values and `a[1, 2]` tuple
  subscripts as unsupported.
- `pass2-syntax-chores` Item 6 rewrites inline `xs[slice(...)]` to
  `ast.Slice` before Pass 1, but `s = slice(1, 5)` stored in a variable
  or passed to a function has no runtime `slice` type.

## Design & Constraints

- Hard prerequisite (why split from `pass2-syntax-chores`): requires a
  new runtime `py2apk/Slice` class with `Integer` (nullable) `start`,
  `stop`, `step` fields, `indices(length)`, type recognition across
  `types.py` and `infer.py`, and subscript dispatch in `collections.py`.
- Keep inline `xs[slice(...)]` fast path from `pass2-syntax-chores`
  allocating zero `Slice` objects.
- Touch `Py2APK/stdlib` after editing `Py2APK/stdlib/py2apk.py`.

## Git Pin Points
- goal first verification passed: `2ee89a1`
- goal last verification passed: `2ee89a1`
