# Plan: Ship ssl context and blocking TLS sockets

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for ssl.create_default_context and javax.net.ssl; claim the goal and inspect socket goal conventions.
- [ ] **Phase 2**: Add Py2APK/stdlib/_ssl.py and Py2APK/stdlib/ssl.py with SSLContext, create_default_context, SSLError, constants, and blocking wrap_socket over javax.net.ssl with system trust.
- [ ] **Phase 3**: Implement SNI/hostname verification and certificate validation at minSdk 23; support connect/send/recv/close/settimeout delegation and clear failure paths.
- [ ] **Phase 4**: Add runtime catalog classes/methods and ty-stubs/javax/net/ssl.pyi; run touch Py2APK/stdlib.
- [ ] **Phase 5**: Add tests/test_ssl.py with compile/catalog checks, rejection tests for insecure modes/unsupported APIs, and a local JVM TLS loopback HTTPS test gated on JDK/Jasmin.
- [ ] **Phase 6**: Run python3 -m unittest tests.test_ssl -v, just check, just lint, and full suite; update docs/covered.md, docs/not-covered.md, and ROADMAP.md.
- [ ] **Phase 7**: Run ripwire quality/doc-drift checks, sila facts verify, write evidence with Verdict: PASS and Memory Writes, commit with [goal: ssl-sockets], certify, run sila goals, and hand off.
