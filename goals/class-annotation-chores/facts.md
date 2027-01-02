# Facts: Close trivial dataclass, property deleter, Queue[T], gzip, and doc chores

## Current State (Verified)

- `_is_dataclass_def` (`Py2APK/compiler_j/types.py:151`) accepts only
  `frozen`, `order`, and `slots` keywords on `@dataclass(...)`.
  `_emit_dataclass` (`Py2APK/compiler_j/module.py:2019`) always generates
  `<init>` and rejects user-defined `__init__`;
  `_is_dataclass` (`Py2APK/compiler_j/infer.py:1048`) controls dataclass
  synthesis in Pass 1.
- `method_kind` (`Py2APK/compiler_j/ast_util.py:47`) recognizes
  `property`, `staticmethod`, and `setter`, not `deleter`.
  `_register_class_function` (`Py2APK/compiler_j/module.py:1675`)
  registers setters under `$set$<name>`,
  `_property_setter` (`Py2APK/compiler_j/places.py:124`) resolves setter
  calls, and
  `_delete_statement` (`Py2APK/compiler_j/containers.py:604`) handles
  only `ast.Name` targets (rejecting `del obj.prop`).
- `_named_subscript_annotation` (`Py2APK/compiler_j/base.py:901`) and
  `_named_subscript_type` (`Py2APK/compiler_j/indexer.py:1013`) handle
  `type[T]`, `Promise[T]` / `asyncio.Task[T]`, and async iterator
  subscripts, but reject `asyncio.Queue[T]`.
- `gzip.compress` (`Py2APK/stdlib/gzip.py:20`) takes only `(data: bytes)`
  and uses `GZIPOutputStream(out)`, with no `compresslevel` or `mtime`.
- Stale doc entries remain for features already shipped:
  - `ROADMAP.md` still lists `map` of multiple sequences, `filter(None, xs)`,
    keyword arguments, dynamic format specs, `base64`, and `async-nio`
    under `Not done`.
  - `docs/not-covered.md` still lists positional-only `/` and `enumerate`
    as a value.

## Design & Constraints

- For `@dataclass(eq=..., init=..., repr=...)`:
  - Require boolean literal values (`True`/`False`); reject non-boolean
    arguments with a clear compile error.
  - When `init=False`, skip `_emit_dataclass_constructor` and allow a
    user-defined `__init__` (if present).
  - When `eq=False` or `repr=False`, skip synthesizing `__eq__` or
    `__repr__` while keeping user-defined overrides if present.
  - Reject `@dataclass(order=True, eq=False)` as CPython does.
- For `@<name>.deleter`:
  - Extend `method_kind` to return `"deleter"` for `@<name>.deleter` on a
    `def <name>(self) -> None:` method.
  - Store deleters as `$del$<name>` on `LocalType` (mirroring `setters`),
    validate zero extra parameters and `None` return, and dispatch
    `del obj.prop` in `_delete_statement` via a new deleter helper
    mirroring `_property_setter`.
- For `asyncio.Queue[T]`:
  - Accept one type argument on `asyncio.Queue[T]` (and imported
    `Queue[T]`) in `_named_subscript_annotation`, `_named_subscript_type`,
    and Pass 1 type inference; reject wrong arity (`Queue[int, str]`).
- For `gzip.compress(data: bytes, compresslevel: int = 9, mtime: int = 0)`:
  - Validate `0 <= compresslevel <= 9` (raise `ValueError` otherwise).
  - Write the 10-byte gzip header (with little-endian 32-bit `mtime`),
    raw deflate payload via `java.util.zip.Deflater(compresslevel, True)`,
    and 8-byte CRC32 + input-size trailer so Android API 21+ and OpenJDK
    match CPython and `gzip.decompress` round-trips cleanly.
  - Run `touch Py2APK/stdlib` after editing `Py2APK/stdlib/gzip.py`.
- No new dependencies.

## Non-Goals

- Dataclass inheritance (base dataclass) or nested dataclasses in JSON.
- `gzip.open` and `gzip.GzipFile`.
- `del obj.attr` on plain fields without a `@<name>.deleter`.
- Runtime-generic `asyncio.Queue[T]` reification on the JVM.

## Git Pin Points
- goal claimed: `09af3e8`
- goal first verification passed: `2ee89a1`
- goal last verification passed: `2ee89a1`
