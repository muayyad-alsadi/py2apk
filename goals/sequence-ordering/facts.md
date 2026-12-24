# Facts: Support lexicographical ordering `<`, `<=`, `>`, `>=` on `list`, `tuple`, and `bytes`

## Measured

2026-12-24, discovered during the `set-comparisons` multi-model critique:
- `<`, `<=`, `>`, and `>=` on `list`, `tuple`, and `bytes` fail with
  `an order needs two numbers or two str`.

## Constraints

- Compare `list`, `tuple`, and `bytes` lexicographically (item by item, then
  by length) matching CPython, including chained comparisons and `bytes`
  unsigned byte ordering (`0..255`).
- Run `touch Py2APK/stdlib` after editing `Py2APK/stdlib/py2apk.py`.
- No new dependency.

## Git Pin Points
- goal created: `d4331db`
