# Plan: Decompress and compress gzip bytes

Design is fixed in [`facts.md`](facts.md). Depends on `byte-arrays`
(implemented). Both functions are subset Python that calls Java.

## Phase 1 — Runtime catalog, type stubs, and wrapper

- [x] Run `sila prime` and `sila recall "gzip"` before editing code.
- [x] Update `_runtime_catalog` in `Py2APK/stdlib_cache.py` to insert
      the `classes` hierarchy rows (`ByteArrayInputStream`,
      `ByteArrayOutputStream`, `InputStream`, `OutputStream`,
      `FilterInputStream`, `InflaterInputStream`, `GZIPInputStream`,
      `FilterOutputStream`, `DeflaterOutputStream`,
      `GZIPOutputStream`) and the `methods` rows needed for
      `decompress` and `compress` (`<init>`, `read()I`, `write(I)V`,
      `write([BII)V`, `toByteArray()[B`, `close()V`).
- [x] Add `ty-stubs/java/io.pyi` (`InputStream`, `OutputStream`,
      `ByteArrayInputStream`, `ByteArrayOutputStream`) and
      `ty-stubs/java/util/zip.pyi` (`GZIPInputStream`,
      `GZIPOutputStream`) so `just check` passes with zero warnings.
- [x] Add `Py2APK/stdlib/gzip.py` with `decompress(data: bytes) -> bytes`
      (read loop via `stream.read()` into `ByteArrayOutputStream`,
      closing `GZIPInputStream` in `finally`, returning
      `out.toByteArray()` after `try ... finally`) and
      `compress(data: bytes) -> bytes` (`GZIPOutputStream(out)`,
      `write(data, 0, len(data))`, closing in `finally`, returning
      `out.toByteArray()` after `try ... finally`).
- [x] Run `touch Py2APK/stdlib` so `ensure_stdlib_jasmin` rebuilds the
      stdlib cache.

## Phase 2 — Table-driven tests and verification

- [x] In `tests/test_gzip_decompress.py`, add compile-time tests for
      `import gzip` and `from gzip import decompress, compress`
      asserting `invokestatic gzip/decompress([B)[B`,
      `invokestatic gzip/compress([B)[B`, and cached `gzip.j` emission
      of `java/util/zip/GZIPInputStream`,
      `java/util/zip/GZIPOutputStream`, `java/io/ByteArrayInputStream`,
      `java/io/ByteArrayOutputStream`, and `close()V`.
- [x] In `tests/test_gzip_decompress.py`, add table-driven rejection
      tests for wrong argument types (`str` instead of `bytes`), wrong
      argument counts (`0` or `2` args), and unsupported attributes
      (`gzip.open`, `gzip.GzipFile`).
- [x] In `tests/test_gzip_decompress.py`, add a JVM round-trip test
      (`jasmin` + `javac` + `java -Xverify:all`, skipped when JDK or
      `jasmin` is absent) covering a table of cases:
      1. Empty payload `b""` (CPython compress -> JVM decompress, and
         JVM compress -> CPython decompress).
      2. ASCII and UTF-8 text payloads.
      3. Binary payload with `0x00`, `0x80`, `0xff` and length > 4096.
      4. Corrupt, truncated, and empty-byte inputs to `decompress`
         raise `java.io.IOException`.
- [x] Run `python3 -m unittest discover -s tests -p test_gzip_decompress.py -v`,
      `just check`, `just lint`, and `python3 -m unittest discover -s tests -v`.

## Phase 3 — Docs and Sila closeout

- [x] Document `gzip.decompress` and `gzip.compress` in
      `docs/covered.md`. Leave `gzip.open`, `gzip.GzipFile`, and
      optional `compresslevel`/`mtime` arguments in
      `docs/not-covered.md`.
- [x] Run `ripwire . --doc-drift --legend=compact` and fix any drift in
      touched docs.
- [x] Record Sila memory (`sila case` or `sila memo` grounded to
      `Py2APK/stdlib/gzip.py` and `Py2APK/stdlib_cache.py`), run
      `sila facts verify`, write `goals/gzip-decompress/evidence.md`
      with `## Memory Writes` and a standalone `Verdict: PASS` line,
      commit with `[goal: gzip-decompress]`, certify with
      `sila goals certify gzip-decompress --evidence=goals/gzip-decompress/evidence.md`,
      run `sila goals`, and run `sila handoff`.
