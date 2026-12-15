# Facts: Decompress and compress gzip bytes

Host `gzip.py` is pure Python. Its `decompress` function walks a gzip
member and calls `zlib.decompressobj`. `zlib` is a C extension
(`lib-dynload/zlib.*.so`). Host `gzip.py` also imports `struct`
(`_struct`, C), `io`, and `os`.

`java.util.zip.GZIPInputStream` reads that same gzip framing and checks
the CRC. `java.util.zip.GZIPOutputStream` writes standard gzip framing
with CRC and size trailer. Both classes exist since Android API 1 and
JDK 1.1. The basic calls do not compile host `gzip.py`.

## Verified compiler and cache facts

- `ensure_stdlib_jasmin` (`Py2APK/stdlib_cache.py:26`) compiles every
  `.py` file under `Py2APK/stdlib/` against the synthetic catalog built
  by `_runtime_catalog` (`Py2APK/stdlib_cache.py:71`).
- `_compile_source` (`Py2APK/cli_compile.py:206`) copies cached `.j`
  files for any module under `Py2APK/stdlib/`. It does not recompile
  stdlib modules against the project's `jars.db`.
- `_runtime_catalog` currently has no `classes` rows and no entries for
  `java.io.ByteArrayInputStream`, `java.io.ByteArrayOutputStream`,
  `java.util.zip.GZIPInputStream`, or `java.util.zip.GZIPOutputStream`.
- `_CallsMixin._search_method` (`Py2APK/compiler_j/calls.py:1284`) and
  `_CompilerBase._related` (`Py2APK/compiler_j/base.py:321`) walk
  `JarCatalog.super_of` (`Py2APK/jar_index.py:227`). Therefore
  `_runtime_catalog` must register the class hierarchy rows
  (`ByteArrayInputStream -> InputStream`,
  `ByteArrayOutputStream -> OutputStream`,
  `GZIPInputStream -> InflaterInputStream -> FilterInputStream -> InputStream`,
  and `GZIPOutputStream -> DeflaterOutputStream -> FilterOutputStream -> OutputStream`)
  so subtype constructor calls and inherited `read()I` / `close()V`
  methods resolve.
- `just check` runs `ty check --error-on-warning Py2APK tests` with
  `extra-paths = ["ty-stubs"]`. Currently `ty-stubs/` only contains
  `ty-stubs/java/lang.pyi`. Adding `java.io` and `java.util.zip`
  imports to `Py2APK/stdlib/gzip.py` requires `ty-stubs/java/io.pyi`
  and `ty-stubs/java/util/zip.pyi`.
- The compiler subset has no `bytes(n)` buffer allocator (`"bytes"` is
  in `_BUILTIN_TYPES` at `Py2APK/compiler_j/types.py:134`, and
  `bytearray` is rejected). `decompress` reads byte-by-byte with
  `stream.read()` (`()I`, returning `-1` at EOF or `0..255`) and writes
  to `ByteArrayOutputStream.write(int)` (`(I)V`).
- `compress` needs no loop: `GZIPOutputStream.write(data, 0, len(data))`
  takes `[BII` directly, and `close()` flushes the gzip trailer before
  `out.toByteArray()`.
- `_try_statement` (`Py2APK/compiler_j/exceptions.py:27`) enters the
  `finally` block from the end of `try` or the catch-all handler. Place
  `return out.toByteArray()` after the `try ... finally` block so
  `stream.close()` always runs on both normal and exception paths.

## Invariants

- Ship `Py2APK/stdlib/gzip.py` with:
  - `decompress(data: bytes) -> bytes` via `ByteArrayInputStream`,
    `GZIPInputStream`, and `ByteArrayOutputStream`.
  - `compress(data: bytes) -> bytes` via `ByteArrayOutputStream` and
    `GZIPOutputStream`.
- Always close `GZIPInputStream` and `GZIPOutputStream` in `finally` so
  native `Inflater`/`Deflater` resources are released.
- Invalid, truncated, or empty-byte input to `decompress` lets
  `GZIPInputStream` raise `java.io.IOException` (`EOFException` or
  `ZipException`) rather than returning silent garbage.
- `compresslevel`, `mtime`, `open`, and `GzipFile` stay out of scope.
- `touch Py2APK/stdlib` after editing `Py2APK/stdlib/gzip.py` so
  `ensure_stdlib_jasmin` rebuilds `~/.cache/py2apk/stdlib_j/`.
- Upstream dependency: `byte-arrays` (implemented).
- Downstream dependent: `urlopen` (calls `gzip.decompress` inside an
  `if` block with `function-import`, `byte-slice`, `bytes-text`, and
  `print-call`). No sibling goal blocks `gzip-decompress`.

## Git Pin Points
- goal first verification passed: `cdb3dcd`
- goal last verification passed: `cdb3dcd`
