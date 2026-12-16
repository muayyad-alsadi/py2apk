# Plan: Basic urllib.request.urlopen

Design is fixed in [`facts.md`](facts.md). All prerequisite goals
(`byte-arrays`, `byte-slice`, `bytes-text`, `print-call`,
`gzip-decompress`, `function-import`) are implemented.

## Phase 1 — Compiler fixes (separate `fix:` commit)

- [x] Run `sila prime` and `sila recall "urlopen"`. Claim the goal.
      Run `ripwire . --impact=SYM --legend=compact` for each function
      to edit.
- [x] Add a JVM regression test for `urllib.parse.quote` first and
      confirm it fails with `NoClassDefFoundError` before the fix.
- [x] `_package_for` (`Py2APK/compiler_j/types.py`): for a stdlib
      source, return the parent package of `module_internal(source)`.
- [x] `_index_source` (`Py2APK/compiler_j/indexer.py`): register
      same-file top-level classes in `imports` (under `class_package`)
      before `_index_functions`.
- [x] `_cast_descriptor` (`Py2APK/compiler_j/base.py`): emit
      `checkcast` for valid reference downcasts; keep rejecting
      unrelated types.
- [x] `_record_import`, `_resolve_type_name`, `_is_type_reference`
      (`Py2APK/compiler_j/module.py`, `base.py`, `calls.py`): resolve
      full dotted module names (`urllib.request.urlopen`,
      `urllib.parse.quote`) while keeping existing last-segment
      bindings (`request.urlopen`, `parse.quote`).

## Phase 2 — Catalog, stubs, and `urllib.request`

- [x] Extend `_runtime_catalog` (`Py2APK/stdlib_cache.py`) with
      `Throwable`, `Exception`, `IOException`, `BufferedInputStream`,
      `URL`, `URLConnection`, and `HttpURLConnection` classes and
      methods (`URL.<init>`, `URL.openConnection`, `URL.toString`,
      `URLConnection.getHeaderField`, `URLConnection.getInputStream`,
      `URLConnection.setRequestProperty`, `URLConnection.getURL`,
      `HttpURLConnection.getResponseCode`,
      `HttpURLConnection.disconnect`, `BufferedInputStream.<init>`,
      `IOException.<init>`).
- [x] Add `ty-stubs/java/net.pyi` and extend `ty-stubs/java/io.pyi`
      (`BufferedInputStream`, `IOException`).
- [x] Add `Py2APK/stdlib/urllib/request.py` with `HTTPHeaders`,
      `HTTPResponse` (`headers`, `status`, `url`, `read`, `getcode`,
      `geturl`, `close`, `__enter__`, `__exit__`), and
      `urlopen(url: str) -> HTTPResponse` (scheme check, `cast`,
      `Accept-Encoding: identity`, status `>= 400` -> `disconnect()` +
      `IOException`).
- [x] Run `touch Py2APK/stdlib`.

## Phase 3 — Proof in `tests/test_urlopen.py`

- [x] Compile table: `import urllib.request` (`urllib.request.urlopen`
      and `request.urlopen`), `from urllib.request import urlopen`, and
      the full sample (`gzip`, slice, `decode`, `print`, `status`,
      `getcode`, `url`, `geturl`, `close`). Assert
      `.class public urllib/request`,
      `checkcast java/net/HttpURLConnection`, `getHeaderField`,
      `getInputStream`, `getResponseCode`, `setRequestProperty`,
      `URLConnection.getURL`, `disconnect`, and `toByteArray` in cached `request.j`.
- [x] Reject table: 0 args, extra args, `int`/`bytes` URL, `timeout=`,
      `Request`, 2-arg `headers.get`, and an unrelated `cast`.
- [x] Loopback JVM round-trip test (`127.0.0.1:0` local HTTP server +
      `compile_project` + Jasmin + `java -Xverify:all`, skipped when
      JDK or `jasmin.jar` is absent; no public internet). Cover plain
      UTF-8 GET, gzip GET + `gzip.decompress`, empty body, redirect,
      missing header (`None` + `== "gzip"`), `status`/`getcode`,
      `url`/`geturl`, 404, 500, refused connection, and a `file:` URL.
- [x] Run `python3 -m unittest discover -s tests -p test_urlopen.py -v`,
      `just check`, `just lint`,
      `python3 -m unittest discover -s tests -v`, and
      `ripwire . --quality-delta --legend=compact`.

## Phase 4 — Docs and Sila closeout

- [x] `docs/covered.md`: document `urllib.request.urlopen`, dotted
      module calls, reference downcasts, and Android limits
      (`INTERNET`, main-thread restriction, cleartext `http://`, no
      default timeout).
- [x] `docs/not-covered.md`: list out-of-scope items (`Request`, POST,
      auth, handlers, `timeout=`, `URLError`/`HTTPError`, `read(n)`,
      `http.client`, `ssl`). Remove any stale claims that `print`,
      function-level `import`, or `bytes` slices do not compile.
- [x] `ROADMAP.md` under `java.net`: name this as the shipped
      `urllib.request` slice, and note follow-ups (`function-defaults`
      for `timeout=`, `urllib-errors`).
- [x] Run `ripwire . --doc-drift --legend=compact` and fix any drift.
- [x] Record Sila memory writes (`sila case` / `sila memo`), run
      `sila facts verify`, write `goals/urlopen/evidence.md` with
      `## Memory Writes` and standalone `Verdict: PASS`, commit with
      `[goal: urlopen]`, certify, run `sila goals`, and run
      `sila handoff`.
