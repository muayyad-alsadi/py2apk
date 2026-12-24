# Facts: Recompile callers when a callee signature or default changes

## Measured

2026-12-24, discovered during the `call-forms` multi-model critique:
- Incremental compilation (`_modified_sources` in `Py2APK/cli_compile.py`)
  only recompiles `.py` files whose own mtime changed.
- When a callee changes a parameter default, parameter order, or `*args` /
  `**kwargs` signature, callers in other modules keep stale `.j` / `.class`
  bytecode that passes old defaults or old arities.

## Constraints

- Changing a callee's public signature or default values must trigger
  recompilation of dependent modules (or invalidate affected callers).
- Unchanged projects must remain fast (do not recompile everything when no
  signature changed).
- No new dependency.

## Git Pin Points
- goal created: `870133d`
