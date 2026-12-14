# Plan: Dump and load a dataclass as JSON

Design is fixed in [`facts.md`](facts.md). Depends on
`dataclass-basic`. Type every new function.

## Phase 1 — Metadata and stdlib stub

- [x] Add `is_dataclass: bool = False` to `LocalType` in
      `Py2APK/compiler_j/types.py`. Set it in `indexer.py` and
      `module.py`, and register `from_json(Ljava/lang/String;)L<Class>;`
      as an `invokestatic` entry in `LocalType.methods` for each
      `@dataclass`.
- [x] Add `Py2APK/stdlib/json.py` as a compilable marker stub (no
      `org.json` import) so `ensure_stdlib_jasmin()` succeeds and
      `Py2APK/stdlib/json.py` shadows the host package.

## Phase 2 — Lower `from_json` and `json.dumps`

- [x] In `Py2APK/compiler_j/module.py`, reject a user-defined
      `from_json` method on a `@dataclass`, and emit
      `public static from_json(Ljava/lang/String;)L<Class>;`.
      Parse with `new org/json/JSONObject`, read required fields via
      `getString`/`getInt`/`getDouble`+`d2f`/`getBoolean`, handle
      optional fields via `has(key)` and `not isNull(key)` falling
      back to the recorded default literal, size `.limit stack`
      dynamically, and call `<init>`.
- [x] In `Py2APK/compiler_j/calls.py` (and `module.py` import binding),
      recognize `json.dumps(...)` and `from json import dumps`.
      - Basic `@dataclass`: emit `new org/json/JSONObject`, `put` per
        field (`f2d` for `float`, `pop` after each `put`), then
        `toString()` or `toString(I)` when keyword `indent: int` is
        passed.
      - Primitives (`str`, `int`, `float`, `bool`): emit
        `JSONObject.quote` for `str` and `String.valueOf` for `int`,
        `float`, `bool`.
      - Reject `json.loads`, non-dataclass objects, wrong arg counts,
        and unsupported keywords (or `indent` on non-`int`).

## Phase 3 — Proof and docs

- [x] `touch Py2APK/stdlib` and add a test confirming
      `ensure_stdlib_jasmin()` compiles `Py2APK/stdlib/json.py`.
- [x] Add table-driven tests in `tests/test_cli_compile_stdlib.py`:
      - Jasmin assertions for `json.dumps(item)`,
        `json.dumps(item, indent=2)`, `from json import dumps`,
        primitive `dumps`, and `InventoryItem.from_json(text)`
        (checking `org/json/JSONObject`, `f2d`, `d2f`, `pop`,
        `has`/`isNull`, and `toString(I)`).
      - Rejection cases: `json.loads`, plain class passed to `dumps`,
        user-defined `from_json` on a `@dataclass`, unsupported
        keyword args, and wrong arg count.
      - Real JVM round-trip test (`jasmin` + `java` with a minimal
        test-only `org.json.JSONObject` shim compiled in the temp dir)
        verifying `dumps` -> `from_json` with all 4 field types,
        omitted optional fields, and `null` optional fields.
- [x] Run `python3 -m unittest tests.test_cli_compile_stdlib -v`,
      then `just check` and `just lint`.
- [x] Document `json.dumps` and `<Dataclass>.from_json` in
      `docs/covered.md`. Leave `json.loads`, lists, and nested
      dataclasses in `docs/not-covered.md`.
- [x] Write `goals/json-values/evidence.md` with a standalone
      `Verdict: PASS` line.
