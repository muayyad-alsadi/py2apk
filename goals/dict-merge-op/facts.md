# Facts: Support dict merge operators `d1 | d2` and `d1 |= d2`

## Measured

2026-12-22, commit `98ca567`, discovered during the `typed-rewrites`
multi-model critique:
- `d1 | d2` on dicts fails to compile with
  `arithmetic needs int or float`.
- `d1 |= d2` also fails.

## Current State

- `_container_binop` (`Py2APK/compiler_j/containers.py:626`) handles
  `+`, `*` on lists and `|`, `&`, `-` on sets, but not `|` on maps.

## Constraints

- `d1 | d2` returns a new dict with `d2` overriding duplicate keys;
  neither input is mutated.
- `d1 |= d2` mutates `d1` in place (`putAll`), so aliases see the
  change.
- Output matches CPython on `tests/idioms/dict_merge.py`.
- No new dependency.
