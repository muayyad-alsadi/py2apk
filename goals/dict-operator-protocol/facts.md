# Facts: Support unannotated empty dict merge and custom __or__/__ior__ operators

## Current State (Verified)

- `docs/not-covered.md:385-386` lists unannotated `a = {}; a |= {...}`
  and custom `__or__`/`__ior__` on user classes as unsupported.
- `_dict_augmented_assign` (`Py2APK/compiler_j/module.py:744`) requires
  a known map type on the target; Pass 1 does not yet infer an empty
  dict's key/value types from a subsequent `|=` merge, and binary `|` /
  `|=` does not dispatch to user-defined `__or__` / `__ior__`.

## Design & Constraints

- Infer `a = {}` key/value types from `a |= {...}` in Pass 1 only when
  alias-safe (do not corrupt aliased dicts with conflicting types).
- Dispatch `|` and `|=` to user-defined `__or__` and `__ior__` methods
  on user classes (falling back to `__or__` when `__ior__` is absent,
  matching CPython).

## Git Pin Points
- goal first verification passed: `2ee89a1`
- goal last verification passed: `2ee89a1`
