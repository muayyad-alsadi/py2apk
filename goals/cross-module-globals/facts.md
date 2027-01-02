# Facts: Support cross-module mutable globals

## Current State (Verified)

- `prepare_globals` (`Py2APK/compiler_j/passes/closures.py:1513`)
  explicitly rejects `from other import count; global count` (verified
  at `tests/test_ast_passes.py:447`), and `docs/not-covered.md:91`
  documents cross-module mutable globals as unsupported.
- `indexer.py` indexes static fields per file, and modules compile
  separately without exporting mutable box handles.

## Design & Constraints

- Hard prerequisite (why split from `pass2-syntax-chores`): requires
  cross-file `indexer.py` export of mutable global boxes and CPython-
  accurate semantics (distinguishing `other.x = 1` shared mutation from
  `from other import x; global x; x = 1` local module rebinding).
- Depends on `pass2-syntax-chores` Item 2 (boxed module statics).

## Git Pin Points
- goal first verification passed: `2ee89a1`
- goal last verification passed: `2ee89a1`
