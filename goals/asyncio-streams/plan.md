# Plan: Implement asyncio streams and open_connection

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for asyncio streams/open_connection; claim the goal and confirm dependencies asyncio-core, ssl-engine, ssl-sockets, tuple-results, optional-defaults, nio-transport are implemented.
- [ ] **Phase 2**: Implement StreamReader and StreamWriter state, byte buffering, partial writes, backpressure Promises, EOF/error handling, and drain/close/wait_closed methods in Py2APK/stdlib/asyncio.py.
- [ ] **Phase 3**: Implement open_connection with async DNS/connect setup off the selector thread, SocketChannel registration, optional TLS handshake through ssl-engine, and pair return metadata.
- [ ] **Phase 4**: Add tests/test_asyncio_streams.py compile table and rejection tests (str write, bad ssl, missing tuple/optional support, sync-only misuse) and local loopback TCP/TLS stream JVM tests including callback-driven async method.
- [ ] **Phase 5**: Run python3 -m unittest tests.test_asyncio_streams -v, just check, just lint, and full suite; update docs/covered.md, docs/not-covered.md, and ROADMAP.md.
- [ ] **Phase 6**: Run ripwire quality/doc-drift checks, sila facts verify, write evidence with Verdict: PASS and Memory Writes, commit with [goal: asyncio-streams], certify, run sila goals, and hand off.
