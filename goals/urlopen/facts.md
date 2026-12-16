# Facts: Basic urllib.request.urlopen

Host `urllib/request.py` imports `base64`, `email`, `hashlib`,
`http.client`, `socket`, `ssl`, and `re` (which pull in `_socket`,
`_ssl`, `_hashlib`, `binascii`, and `_sre`). One GET does not need
them.

`java.net.HttpURLConnection` speaks HTTP and HTTPS. For this basic call
it is the Java stand-in for `_socket` and `_ssl`. The `socket` goal
remains separate, and this goal does not wait for it.

`Py2APK/stdlib/urllib/parse.py` already exists, so `urllib` is a
package. `resolve_module` (`Py2APK/module_resolve.py`) loads
`urllib/request.py` without an `__init__.py`.

## Sample that must compile and run

```python
import urllib.request

def show(url: str) -> None:
    with urllib.request.urlopen(url) as response:
        data = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            import gzip

            data = gzip.decompress(data)
        print(response.headers.get("Content-Type"))
        print(data[:300].decode("utf-8", errors="replace"))
```

## Verified compiler gaps (at `da1546b`)

1. `_package_for` (`Py2APK/compiler_j/types.py`) ignores the stdlib
   tree. `urllib/parse.py` emits `.class public parse`, while callers
   emit `urllib/parse`. That throws `NoClassDefFoundError` at run time.
2. `_index_source` (`Py2APK/compiler_j/indexer.py`) indexes module
   functions before registering same-file classes in `imports`. A
   module function returning a local class (`-> HTTPResponse`) fails
   with `unknown type`.
3. `_cast_descriptor` (`Py2APK/compiler_j/base.py`) accepts only
   upcasts. `URL.openConnection()` returns `URLConnection`, so
   `cast(HttpURLConnection, ...)` needs `checkcast` for downcasts.
4. `import urllib.request` binds only the last segment (`request`).
   Calling `urllib.request.urlopen(...)` fails with
   `unknown type 'urllib'`.

## Verified codebase facts

- Stdlib files compile through `ensure_stdlib_jasmin` against
  `_runtime_catalog` (`Py2APK/stdlib_cache.py`), not the project
  `jars.db`. `_runtime_catalog` needs `java/lang/Throwable`,
  `java/lang/Exception`, `java/io/IOException`,
  `java/io/BufferedInputStream`, `java/net/URL`,
  `java/net/URLConnection`, and `java/net/HttpURLConnection` plus the
  methods `request.py` calls.
- `just check` runs `ty check` with `ty-stubs/`. Adding `java.net` and
  `BufferedInputStream` / `IOException` imports requires
  `ty-stubs/java/net.pyi` and additions to `ty-stubs/java/io.pyi`.
- `Py2APK/compiler_j/exceptions.py` requires `__exit__` parameters to
  be object types (`Throwable`), matching `Py2APK/stdlib/contextlib.py`.
- `compiler_j` does not support default parameter values on normal
  functions or methods, so `timeout=` and 2-arg `headers.get(name, x)`
  stay out of scope.
- `BufferedInputStream` around `getInputStream()` nearly doubles read
  throughput on large bodies with one line of code.

## Invariants

- `urlopen(url: str) -> HTTPResponse` opens with `java.net.URL` and
  `java.net.HttpURLConnection`. It sends the request before returning,
  so connection and HTTP errors come from `urlopen`.
- Only `http://` and `https://` URLs are accepted. Other schemes raise
  `java.io.IOException` before the downcast (avoiding
  `ClassCastException`).
- Status codes of 400 or higher disconnect the connection and raise
  `java.io.IOException(f"HTTP Error {status}")`.
- The request sets `Accept-Encoding: identity`. This matches CPython
  and stops Android's `HttpURLConnection` from silently stripping
  `Content-Encoding: gzip` before the caller's `gzip` check runs.
- `HTTPResponse` provides:
  - `headers` (`HTTPHeaders`) with `headers.get(name: str) -> str`
    (typed as `str` because `compiler_j` does not yet support
    `str | None` return annotations; returns Java `null` / `None` at
    runtime when absent)
  - `read() -> bytes` (copies `BufferedInputStream(getInputStream())`
    into `ByteArrayOutputStream`, closes the stream in `finally`, and
    returns `out.toByteArray()` after `try ... finally`; call once)
  - `status: int` and `getcode() -> int`
  - `url: str` and `geturl() -> str` (via `getURL().toString()`)
  - `close() -> None` (calls `disconnect()`)
  - `__enter__() -> HTTPResponse`
  - `__exit__(exc_type: Throwable, exc_value: Throwable, traceback: Throwable) -> bool`
    (calls `close()` and returns `False`)
- `headers.get(name)` calls `getHeaderField(name)` and returns `None`
  (Java `null`) when a header is missing, matching CPython. `== "gzip"`
  and `is None` handle `null` safely on the JVM.
- Platform redirect handling stays as-is (same-scheme redirects follow;
  `http` <-> `https` redirects do not). Do not write a redirect loop.
- `import a.b` binds both `a.b` and `b`; `from a.b import f` also works.
- `cast` emits `checkcast` for valid reference downcasts and keeps
  rejecting unrelated types.
- Do not compile host `urllib/request.py`, `http/client.py`, or `ssl.py`.
- After editing `Py2APK/stdlib/`, run `touch Py2APK/stdlib`.

## Android limits to document

- The app needs `android.permission.INTERNET` (only the `weather`
  template includes it today).
- Calling `urlopen` on the main thread throws
  `NetworkOnMainThreadException` (not an `IOException`).
- Android blocks cleartext `http://` by default at `targetSdkVersion`
  28 and above.
- There is no default socket timeout yet; a stalled peer can block
  until the OS times out.

## Out of scope

- `timeout=` (needs general function defaults in `compiler_j`).
- `URLError` and `HTTPError` subclasses (needs `super().__init__(msg)`
  on Java exception bases).
- `Request`, `data=` (POST), auth, cookies, handlers, `read(n)`,
  2-arg `headers.get(name, default)`, `http.client`, and `ssl`.

## Git Pin Points
- goal claimed: `da1546b`
- goal first verification passed: `0466af9`
- goal last verification passed: `0466af9`
