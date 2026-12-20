# Plan: Implement simple requests HTTP client over HttpURLConnection

## Phase 1 — Runtime Catalog & Type Stubs

- [ ] Add missing API-1-safe `URLConnection`, `HttpURLConnection`,
      `OutputStream`, and `SocketTimeoutException` entries to
      `Py2APK/stdlib_cache.py` (`setRequestMethod`, `setDoOutput`,
      `URLConnection.getOutputStream`,
      `HttpURLConnection.getErrorStream`, `HttpURLConnection.getResponseMessage`,
      `setInstanceFollowRedirects`, `OutputStream.write([B)V`,
      `flush()V`, `close()V`, `getHeaderFieldKey(I)`,
      `getHeaderField(I)`).
- [ ] Mirror those signatures in `ty-stubs/java/net.pyi` (and
      `ty-stubs/java/io.pyi` if `OutputStream` methods are missing) so
      `just check` passes cleanly.

## Phase 2 — Core `Py2APK/stdlib/requests.py` Implementation

- [ ] Define exception hierarchy: `RequestException(IOException)`,
      `HTTPError(RequestException)`, `ConnectionError(RequestException)`,
      `Timeout(RequestException)`.
- [ ] Implement `Response` with `status_code`, `reason`, `ok`, `url`,
      `headers` (lowercase/case-insensitive lookup), `content` (`bytes`),
      `text` (`str`), `json()` via `json.loads`, `raise_for_status()`,
      `close()`, and `__enter__` / `__exit__`.
- [ ] Implement URL query building with `urllib.parse.urlencode` for
      `params=` (preserving any existing query string on `url`).
- [ ] Implement `request(method, url, params=None, data=None, headers=None, timeout=None, json=None, allow_redirects=True)`
      over `HttpURLConnection`:
      - Validate `http://` / `https://` scheme; reject unknown schemes
        with `RequestException`.
      - Apply `setRequestMethod`, `setInstanceFollowRedirects`,
        `setConnectTimeout` / `setReadTimeout` (seconds to ms), and
        request headers (including `Accept-Encoding: identity`).
      - Encode `json=` via `json.dumps` (setting
        `Content-Type: application/json` if not set) and `data=` (`bytes`,
        `str`, or `dict` form-encoded via `urlencode` with
        `application/x-www-form-urlencoded`).
      - Read response body from `URLConnection.getInputStream()` or
        `HttpURLConnection.getErrorStream()`
        for HTTP 4xx/5xx, populate headers/status/reason, and disconnect
        in `finally`.
      - Map `SocketTimeoutException` to `Timeout` and other `IOException`
        failures to `ConnectionError`.
- [ ] Add module-level wrappers: `get`, `post`, `put`, `delete`, `head`,
      `patch`, and `options`.
- [ ] Run `touch Py2APK/stdlib` after creating/editing stdlib files.

## Phase 3 — Verification, Docs & Evidence

- [ ] Add `tests/test_requests.py` with local `http.server` JVM + CPython
      parity tests covering:
      - `requests.get` with `params=` and `headers=`, inspecting
        `status_code`, `ok`, `text`, `content`, `headers`, and `json()`.
      - `requests.post` with `json=` and `data=` (`str`, `bytes`, `dict`).
      - `requests.request`, `put`, `delete`, `head`, `with requests.get(...) as resp:`.
      - 4xx/5xx status handling (`ok is False`, body readable,
        `raise_for_status()` raises `HTTPError`).
      - Rejection/error paths (invalid scheme, timeout, connection error).
      - Stdlib cache compilation test verifying cached Jasmin stays API-1-safe.
- [ ] Update `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`,
      then run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`.
- [ ] Write `goals/requests-client/evidence.md` with a standalone
      `Verdict: PASS` line and a `sila/memory-writes/v1` block.

## Phase 4 — Attribution & Registry Closure

- [ ] Check all completed tasks in `goals/requests-client/plan.md`.
- [ ] Commit with `(goals/requests-client/goal.md)` under `feat:`.
- [ ] Certify via `sila goals certify requests-client --evidence=goals/requests-client/evidence.md`
      or `sila goals audit requests-client`.
- [ ] Run `sila goals` to reconcile `goals/README.md`, commit receipts,
      and verify `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and clean
      `git status`.
