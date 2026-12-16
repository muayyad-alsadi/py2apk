# Evidence: Basic urllib.request.urlopen

Verdict: PASS

## Implementation Summary

- Phase 1 (`c56a8a3`): fixed four `Py2APK/compiler_j` blockers —
  `_package_for` (`Py2APK/compiler_j/types.py`) for nested stdlib
  packages, `_index_source` (`Py2APK/compiler_j/indexer.py`) for
  same-file class annotations on module functions, `_cast_descriptor`
  (`Py2APK/compiler_j/base.py`) for valid reference downcasts with
  `checkcast`, and dotted imported module resolution across
  `module.py`, `base.py`, and `calls.py`.
- Phase 2: extended `_runtime_catalog` (`Py2APK/stdlib_cache.py`) with
  `Throwable`, `Exception`, `IOException`, `BufferedInputStream`,
  `URL`, `URLConnection`, and `HttpURLConnection`; added
  `ty-stubs/java/net.pyi` and extended `ty-stubs/java/io.pyi`; added
  `Py2APK/stdlib/urllib/request.py` (`HTTPHeaders`, `HTTPResponse`,
  `urlopen`) with `Accept-Encoding: identity`, `BufferedInputStream`,
  scheme validation, status `>= 400` raising `IOException`, `status` /
  `getcode()`, `url` / `geturl()`, `close()`, and `with` support.
- Phase 3: added `tests/test_urlopen.py` covering dotted/short/from
  import forms, cached Jasmin package and bytecode checks, 9 table-driven
  rejection cases, a `urllib.parse.quote` JVM regression test, and an
  8-case local loopback HTTP JVM round-trip test (`127.0.0.1:0`,
  `java -Xverify:all`).
- Phase 4: updated `docs/covered.md`, `docs/not-covered.md`, and
  `ROADMAP.md`.

## Verification Results

- `touch Py2APK/stdlib`: exit 0.
- `just check`: `ty check --error-on-warning Py2APK tests` — All checks passed!
- `ruff check` on all 10 touched Python/stub files: All checks passed!
  (`just lint` reports only the 6 pre-existing errors on untouched files.)
- `ripwire . --quality-delta=da1546..HEAD --legend=compact`: `gating="0"`, exit 0.
- `ripwire . --doc-drift --legend=compact`: zero drift on all touched docs
  (`docs/covered.md`, `docs/not-covered.md`, `ROADMAP.md`,
  `goals/urlopen/*.md`).
- `python3 -m unittest discover -s tests -p test_urlopen.py -v`:
  Ran 5 tests in 9.692s — OK (plain, gzip + `gzip.decompress`, empty,
  redirect, missing header `None`, 404, 500, `file:` URL, refused port,
  and `urllib.parse.quote` on `java -Xverify:all`).
- `python3 -m unittest discover -s tests -v`:
  Ran 195 tests in 28.647s — OK.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "urlopen",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "urlopen", "matches": 1}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_9b5b0aa0"}],
  "facts_verify": {
    "exit_code": 1
  },
  "handoff": {
    "id": "hoff_2b657f00ff0c"
  }
}
```
