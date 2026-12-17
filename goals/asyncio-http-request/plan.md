# Plan: Prove callback-driven weather-like asyncio HTTP request

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for callback-driven asyncio HTTP; claim the goal and confirm all dependency goals are implemented.
- [ ] **Phase 2**: Add tests/test_asyncio_http.py with a weather-like typed payload and callback/UI-listener entry that invokes an async method (no async main).
- [ ] **Phase 3**: Implement the HTTP GET helper/test flow with ssl context, urlparse, open_connection, str.encode, write/drain, read(-1), partition, decode, and typed JSON parse using existing dataclass/Gson support.
- [ ] **Phase 4**: Add local loopback HTTP and TLS test servers covering success, non-2xx, connect/read errors, and certificate/hostname failure; assert no public network usage and no UI-thread blocking.
- [ ] **Phase 5**: Run python3 -m unittest tests.test_asyncio_http -v, just check, just lint, and full suite; document the supported pattern and out-of-scope HTTP/TLS features in docs/covered.md, docs/not-covered.md, ROADMAP.md, and README.md.
- [ ] **Phase 6**: Run ripwire quality/doc-drift checks, sila facts verify, write evidence with Verdict: PASS and Memory Writes, commit with [goal: asyncio-http-request], certify, run sila goals, and hand off.
