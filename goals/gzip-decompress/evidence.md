# Evidence: Decompress and compress gzip bytes

Verdict: PASS

## Implementation Summary

- Added `Py2APK/stdlib/gzip.py` with `decompress(data: bytes) -> bytes`
  (`ByteArrayInputStream`, `GZIPInputStream`, `ByteArrayOutputStream`,
  `try ... finally` close before `return`) and `compress(data: bytes) -> bytes`
  (`ByteArrayOutputStream`, `GZIPOutputStream`, `try ... finally` close
  before `return`).
- Updated `_runtime_catalog` in `Py2APK/stdlib_cache.py` with the
  `classes` hierarchy and `methods` rows for `InputStream`,
  `OutputStream`, `ByteArrayInputStream`, `ByteArrayOutputStream`,
  `FilterInputStream`, `InflaterInputStream`, `GZIPInputStream`,
  `FilterOutputStream`, `DeflaterOutputStream`, and `GZIPOutputStream`.
- Added `ty-stubs/java/io.pyi` and `ty-stubs/java/util/zip.pyi`.
- Added `tests/test_gzip_decompress.py` with compile-time checks,
  table-driven rejection tests, and `java -Xverify:all` JVM round-trip
  and `IOException` tests.

## Verification Results

- `touch Py2APK/stdlib`: exit 0 (rebuilt stdlib Jasmin cache).
- `just check`: `ty check --error-on-warning Py2APK tests` — All checks passed!
- `ruff check Py2APK/stdlib/gzip.py Py2APK/stdlib_cache.py ty-stubs/java/io.pyi ty-stubs/java/util/zip.pyi tests/test_gzip_decompress.py`: All checks passed!
  (`just lint` reports 6 pre-existing warnings in untouched files outside this branch's scope.)
- `python3 -m unittest discover -s tests -p test_gzip_decompress.py -v`:
  Ran 4 tests in 3.032s — OK (including `jasmin` + `javac` +
  `java -Xverify:all` round-trips for `b""`, ASCII, UTF-8, and 5120-byte
  `0x00..0xff` binary payload in both CPython<->JVM directions, plus
  `IOException` checks for empty bytes, corrupt header, truncated stream,
  and bad trailer).
- `python3 -m unittest discover -s tests -v`:
  Ran 190 tests in 25.328s — OK (after integrating all 5 goals on `goal/urlopen-prereqs`).

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "gzip-decompress",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "gzip decompress", "matches": 1}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_ef521a8a"}],
  "facts_verify": {
    "exit_code": 1
  },
  "handoff": {
    "id": "hoff_eee1a00ca3ea"
  }
}
```
