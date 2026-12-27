# Facts: Non-blocking network with one `select` thread

Read [docs/asyncio-threads.md](../../docs/asyncio-threads.md) first. It
has the study of all ways.

## Measured

2026-12-20, emulator with Android 35, and a local HTTPS server that
answered only when 100 connections were open:

- 100 tasks sent two HTTPS requests each. 200 of 200 were correct.
- 100 connections were open at one time, with one pool thread and one
  `select` thread.
- The time was the same as with 100 blocking threads: 8 to 9 s for both.
  The test setup was the slow part. Measure again with a faster server.

2026-12-27, commit `0ac31a1`, OpenJDK 25, the I/O pool of `async-suspend`:
100 and 500 requests open only 64 connections, with 81 threads of ours
(including the write pool of up to 16 and close pool of up to 4 in
`Py2APK/compiler_j/module.py`).

## What is missing for real use

- **DNS.** `InetAddress.getByName` blocks. Run it on the I/O pool with a
  ceiling of at most 4 concurrent lookups, single-flight deduplication per
  host, short-TTL cache, IP-literal bypass (`127.0.0.1`, `::1`), and try
  each address returned by `InetAddress.getAllByName`.
- **Time limits,** for `connect` (including pool wait), `sock_connect`
  (including TLS), `sock_read`, and `total` (running until the body ends).
- **HTTP/1.1 & `_exchange` boundary.** Redirects and gzip are above
  `_exchange`, while cookies, `proxy=`, `Accept-Encoding`, the empty `POST`
  body, the `Content-Length` check, time limits, and error classes are
  **inside** `_send_raw` (`Py2APK/stdlib/requests.py:886`). The new NIO
  client must preserve all of them (reusing `_cookie_header_for`,
  `_store_cookies`, `_parse_proxy`), stream bodies with incremental
  `Inflater` for `gzip`/`deflate`, drain/close unread redirect bodies, and
  handle `1xx`, `HEAD`/`204`/`304`, chunk extensions/trailers, and cut
  replies (`ClientPayloadError`).
- **Writes** that start sending immediately and wait in `drain()` only when
  buffered bytes exceed the high-water mark.
- **TLS on old Android.** `setEndpointIdentificationAlgorithm` needs API 24.
  `aiohttp` works on API 21 today (`blank` and `helloworld` use
  `minSdkVersion: 21`), and must still work. Below API 24, verify the host
  name with `HttpsURLConnection.getDefaultHostnameVerifier()` after the
  handshake and before any data (only when the API 24 method is missing,
  because OpenJDK's default verifier returns false). Without hostname
  verification, the connection must fail.
- **A limit of connections.** CPython `aiohttp` defaults to `limit=100`. A
  test with more connections must use `TCPConnector(limit=0)`.

## Design rules

- **The `select` thread** is a daemon thread that only waits, marks sockets
  ready, and completes a `Promise`. It runs no TLS, no `NEED_TASK`, no
  parser, and no user code.
- **Only the `select` thread** registers, changes, and cancels keys. Other
  threads enqueue a request and call `Selector.wakeup()`.
- **One interest at a time.** Readiness clears the interest op; the task
  re-arms it when needed (prevents `select` busy-looping).
- **Errors.** A per-key error fails only that connection. If `Selector`
  fails, all waiters get an error and the next connection opens a new one.
- **TLS** runs on the 16-thread compute pool (including `SSLEngine`
  `NEED_TASK`), with one short per-`SSLEngine` guard never held across an
  `await`, handling `BUFFER_OVERFLOW`/`BUFFER_UNDERFLOW` resizes,
  `createSSLEngine(host, port)` for SNI, and one shared `SSLContext` loaded
  on the pool (never on the UI thread).
- **Buffers.** Idle connections hold no ~16 KB TLS buffer; readers pause at
  2x their limit.
- **Cancel** can come from the UI thread; it only queues the close and wakes
  the selector. Cancelling one DNS waiter does not cancel other waiters for
  the same host.
- **Old-Android `Buffer` ABI.** Declare `flip`, `clear`, `position`, and
  `limit` on `java/nio/Buffer` (not `ByteBuffer`) in `Py2APK/stdlib_cache.py`.
- **Android cleartext & proxy.** Check `NetworkSecurityPolicy` (API 23 / 24+)
  for plain HTTP on `SocketChannel`. Support `trust_env=True` for device
  proxy settings (and document the behavior change from `HttpURLConnection`
  in `docs/not-covered.md`).
- **Type stubs & cache.** Add `ty-stubs/java/nio/`, `SSLEngine` in
  `ty-stubs/javax/net/ssl.pyi`, and new `aiohttp` APIs in
  `ty-stubs/aiohttp.pyi`. Run `touch Py2APK/stdlib` after editing stdlib.

## `HttpEngine`: decided, no

`android.net.http.HttpEngine` requires API 34 (or S extension 7), cannot
serve `open_connection`, WebSocket ws_connect, or JVM tests, and old devices still
need NIO. Two HTTP clients would produce two behaviors.

## Non-Goals (Never, with reasons)

- **Files and SQLite:** `FileChannel` is not a `SelectableChannel`, and
  SQLite blocks in native code.
- **HTTP/2:** CPython `aiohttp` client does not implement it, and it requires
  ALPN (API 29+), HPACK, binary framing, and flow control.
- **Server (`start_server`):** `async-suspend` already decided apps are
  clients, not servers.

## Git Pin Points
- goal created: `a84d388`
- goal claimed: `5d0f709`
- goal first verification passed: `837153f`
- goal last verification passed: `837153f`
