# Facts: Ship ssl context and blocking TLS sockets

## Architectural Invariants & Constraints
- Do not compile host ssl/_ssl; ship packaged stdlib modules, touch Py2APK/stdlib, add exact runtime catalog entries and ty-stubs/javax/net/ssl.pyi.
- Use Android API-1 javax.net.ssl classes/methods; for minSdk 23 hostname verification must not depend solely on API-24-only SSLParameters endpoint identification; use a verified hostname check/certificate chain policy available at minSdk 23.
- create_default_context enables certificate validation and hostname checking by default; no plaintext fallback and no silent trust-all; reject unsupported insecure verify modes in this slice.
- TLS socket must be usable with _socket socket and expose connect/send/recv/close/settimeout compatible behavior; server_hostname provides SNI and verification target; errors surface as SSLError/IOException.
- No client certificates, custom key loading, or cipher configuration in this first slice unless explicitly scoped; document remaining ssl APIs.
- Test with local JVM TLS server/test trust setup gated on JDK/Jasmin; no public internet; run just check, just lint, full tests, and doc-drift.

## File & Interface Contracts
- Relevant files:
  - `Py2APK/stdlib/_ssl.py`
  - `Py2APK/stdlib/ssl.py`
  - `Py2APK/stdlib_cache.py`
  - `ty-stubs/javax/net/ssl.pyi`
  - `tests/test_ssl.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`

## Git Pin Points
- goal created: `b482a6e`
