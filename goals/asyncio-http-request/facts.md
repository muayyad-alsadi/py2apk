# Facts: Prove callback-driven weather-like asyncio HTTP request

## Architectural Invariants & Constraints
- Do not require async def main, asyncio.run, or blocking the UI thread; the callback starts an async method and returns immediately, with completion/error observable asynchronously.
- Use a weather-like typed dataclass/Gson payload path, not GitHub-specific APIs; tests use local loopback HTTP/TLS servers and never public internet or secrets.
- HTTP/1.1 request is correct: method/path/version, Host, User-Agent, Accept, Connection: close, CRLF headers/body separator; HTTPS verifies certificates/hostname; non-2xx and malformed responses surface clear errors.
- Scope explicitly keeps chunked transfer encoding, redirects, HTTP auth/cookies, HTTP/2, proxy, and other aiohttp features out; document them in not-covered/ROADMAP.
- All used syntax/features must already be supported by dependencies; if a gap appears, split a new goal rather than weakening tests or hiding errors.
- Gate JVM/local TLS tests on JDK/Jasmin availability; run check, lint, full suite, doc-drift, and quality gates.

## File & Interface Contracts
- Relevant files:
  - `tests/test_asyncio_http.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`
  - `README.md`

## Git Pin Points
- goal created: `b482a6e`
