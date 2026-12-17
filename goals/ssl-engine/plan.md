# Plan: Add non-blocking TLS with javax.net.ssl.SSLEngine

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for SSLEngine non-blocking TLS; claim the goal and inspect nio-transport and ssl-sockets APIs.
- [ ] **Phase 2**: Implement Py2APK/stdlib/_ssl_engine.py with client handshake and application-data wrap/unwrap state machine using SSLEngine and ByteBuffer.
- [ ] **Phase 3**: Integrate the ssl-sockets SSLContext trust/hostname policy with SSLEngine SNI and verification; add clear TLS failure and close_notify handling.
- [ ] **Phase 4**: Add catalog/stub rows for any new javax.net.ssl classes/methods and run touch Py2APK/stdlib.
- [ ] **Phase 5**: Add tests/test_ssl_engine.py with deterministic buffer/state tests, partial-record/overflow/underflow rejection tests, and a local JVM TLS engine test gated on JDK/Jasmin.
- [ ] **Phase 6**: Run python3 -m unittest tests.test_ssl_engine -v, just check, just lint, and full suite; update docs/covered.md, docs/not-covered.md, and ROADMAP.md.
- [ ] **Phase 7**: Run ripwire quality/doc-drift checks, sila facts verify, write evidence with Verdict: PASS and Memory Writes, commit with [goal: ssl-engine], certify, run sila goals, and hand off.
