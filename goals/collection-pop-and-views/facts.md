# Facts: Support `dict.popitem()`, `set.pop()`, and `dict.keys()` set operations

## Measured

2026-12-24, discovered during the `keyerror-message` and `set-comparisons`
multi-model critiques:
- `dict.popitem()` and `set.pop()` fail to compile even on non-empty
  collections.
- `d.keys() - s` and `d.keys().isdisjoint(...)` fail to compile.

## Constraints

- `dict.popitem()` removes and returns the last inserted `(key, value)` pair
  (LIFO, matching CPython 3.7+ on `LinkedHashMap`), raising `KeyError` when
  empty.
- `set.pop()` removes and returns an element, raising `KeyError` when empty.
- `d.keys()` supports set operators (`|`, `&`, `-`, `^`) and `isdisjoint`.
- Run `touch Py2APK/stdlib` after editing `Py2APK/stdlib/py2apk.py`.
- No new dependency.

## Git Pin Points
- goal created: `d4331db`
