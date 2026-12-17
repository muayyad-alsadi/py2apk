# Facts: Add non-blocking TLS with javax.net.ssl.SSLEngine

## Architectural Invariants & Constraints
- Use API-1 javax.net.ssl.SSLEngine and java.nio ByteBuffer; never run blocking SSLSocket operations on the selector thread.
- Drive handshake and wrap/unwrap loops as a resumable state machine with explicit NEED_READ, NEED_WRITE, BUFFER_UNDERFLOW, BUFFER_OVERFLOW, closed, and failed states; no busy spin or missing progress.
- Reuse ssl-sockets trust certificate and hostname/SNI verification policy for the engine; never accept unverified certificates or silently fall back to plaintext.
- Size crypto buffers from SSLSession packet/application sizes with bounded grow fallback; preserve bytes across partial records, TLS close_notify, application EOF, and peer errors.
- Expose an interface that asyncio-streams can feed ciphertext and consume plaintext/ciphertext deterministically; make every state transition testable without real sockets.
- Add runtime catalog/stub entries if needed, touch Py2APK/stdlib, and test locally with JDK/Jasmin or deterministic buffer fixtures; no public internet.

## File & Interface Contracts
- Relevant files:
  - `Py2APK/stdlib/_ssl_engine.py`
  - `Py2APK/stdlib/ssl.py`
  - `Py2APK/stdlib_cache.py`
  - `tests/test_ssl_engine.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`

## Git Pin Points
- goal created: `b482a6e`
