# Facts: Implement asyncio streams and open_connection

## Architectural Invariants & Constraints
- open_connection returns a pair usable as reader, writer = await asyncio.open_connection(host, port, ssl=ctx) through tuple-results metadata; support ssl=None omitted through optional-defaults and provided SSLContext for HTTPS.
- Streams use selector-driven non-blocking SocketChannel/SSLEngine operations; DNS resolution and any blocking setup run off the selector thread; never block the selector or UI/main thread.
- StreamReader honors n<0 -> read until EOF, n==0 -> empty bytes, and exact n buffering; readexactly raises EOF-style error, readline/readuntil handle CRLF/LF and EOF; partial reads/writes and backpressure are correct.
- StreamWriter.write accepts bytes only, queues partial writes, drain returns a Promise that completes when backpressure clears, close is idempotent, wait_closed waits for flush/close_notify; errors propagate without hanging.
- Plain TCP has no plaintext downgrade on TLS failure; TLS uses ssl-engine verification/SNI and rejects trust/hostname failures; close/timeout/cancel paths release channels/keys.
- Keep API-level minSdk 23 compatibility, exact catalog/stubs, touch Py2APK/stdlib, and test with local loopback HTTP and TLS servers gated on JDK/Jasmin.

## File & Interface Contracts
- Relevant files:
  - `Py2APK/stdlib/asyncio.py`
  - `Py2APK/stdlib_cache.py`
  - `ty-stubs/java/nio/channels.pyi`
  - `tests/test_asyncio_streams.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`

## Git Pin Points
- goal created: `b482a6e`
