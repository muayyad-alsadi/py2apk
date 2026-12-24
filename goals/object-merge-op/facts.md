# Facts: Support runtime `object | object` merge dispatch in `py2apk.operate`

## Measured

2026-12-24, deferred from the `dict-merge-op` multi-model critique:
- Typed `dict | dict` and `set | set` dispatch at compile time, but untyped
  `object | object` (such as values returned by `json.loads`) is rejected at
  compile time.

## Constraints

- Extend runtime operator dispatch in `Py2APK/stdlib/py2apk.py` and wire
  `object | object` in `Py2APK/compiler_j/containers.py` for `Map` and `Set`
  instances, raising `TypeError` for unsupported runtime types.
- Typed `dict | dict` and `set | set` keep their compile-time lowering with
  no runtime dispatch overhead.
- No new dependency.

## Git Pin Points
- goal created: `870133d`
