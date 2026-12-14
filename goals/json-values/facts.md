# Facts: Dump and load a dataclass as JSON

`json` is pure Python. `json/decoder.py` and `json/encoder.py` prefer
the C accelerator `_json` and otherwise use `re`. `_json` is the C
piece. Android already has `org.json.JSONObject` and `JSONArray`.
The pure Python package is not compiled. A small `json.py` stub plus
compiler rules cover `dumps` and `<Dataclass>.from_json`.

## Current state (verified)

- `docs/not-covered.md` lists `json` as not bundled.
- A mixed dict is rejected. A JSON object is mixed, so `json.loads`
  must not return a dict. It rebuilds the dataclass from field types.
- `dataclass-basic` records dataclass fields (`str`, `int`, `float`,
  `bool`) and trailing literal defaults, but `LocalType` in
  `Py2APK/compiler_j/types.py` does not yet carry an `is_dataclass`
  flag.
- `org.json.JSONObject` in Android's `android.jar` has:
  - `put(String, boolean)`, `put(String, double)`, `put(String, int)`,
    `put(String, long)`, `put(String, Object)` — **no `put(String, float)`**.
    Every `put` returns `org/json/JSONObject` and leaves it on the stack.
  - `toString() -> String` and `toString(int) -> String`.
  - `quote(String) -> String` (static).
  - `has(String) -> boolean`, `isNull(String) -> boolean`,
    `getString`, `getInt`, `getDouble`, `getBoolean`.
- `float` in this compiler is `F`. Writing a `float` field must emit
  `f2d` before `put(Ljava/lang/String;D)Lorg/json/JSONObject;`. Reading
  a `float` field emits `getDouble` then `d2f`.
- `Py2APK/stdlib_cache.py` compiles every `.py` under `Py2APK/stdlib/`
  against `_runtime_catalog`, which does not contain `org.json`.
  `Py2APK/stdlib/json.py` must therefore compile cleanly as a marker
  stub without importing `org.json`.
- Host OpenJDK does not ship `org.json.JSONObject`. JVM runtime tests
  need a small test-only `org.json.JSONObject` shim compiled in the
  temp test directory.

## Invariants

- Ship `Py2APK/stdlib/json.py`. It wins over the host package and
  compiles cleanly under `ensure_stdlib_jasmin()`.
- Support both `import json; json.dumps(x)` and
  `from json import dumps; dumps(x)`.
- `json.dumps(item)` on a basic `@dataclass` returns `str`. Keys are
  the field names. Optional keyword `indent: int` lowers to
  `JSONObject.toString(I)Ljava/lang/String;`. Every `put` is popped.
- `json.dumps(x)` on `str`, `int`, `float`, or `bool` returns `str`
  via `JSONObject.quote` or `String.valueOf` (without `indent`).
- `<Dataclass>.from_json(text: str)` is emitted as `public static` on
  each basic `@dataclass` and registered in `LocalType.methods` as
  `invokestatic`. A user-defined `from_json` method on a `@dataclass`
  is rejected.
- In `from_json`, required fields use `getString`/`getInt`/`getDouble`
  + `d2f`/`getBoolean`. Optional fields (with recorded defaults) check
  `has(key)` and `not isNull(key)`; if absent or `null`, push the
  recorded default literal, else read with `get*`.
- Compute `.limit stack` dynamically for `from_json` and `dumps` to
  account for 2-slot `double` operands and multi-field `<init>` calls.
- Lists, nested dataclasses, plain (non-dataclass) objects, unsupported
  `dumps` keywords, and `json.loads` stay rejected.
- Do not import host `json`, `_json`, or `re`.

## Git Pin Points
- goal claimed: `66edce3`
- goal first verification passed: `6728b57`
- goal last verification passed: `6728b57`
