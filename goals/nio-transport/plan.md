# Plan: Add non-blocking Java NIO transport for asyncio

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for asyncio NIO transport; claim the goal and inspect runtime catalog/stub patterns.
- [ ] **Phase 2**: Add NIO helper classes and functions in Py2APK/stdlib/_asyncio_nio.py for non-blocking SocketChannel connect/read/write, Selector registration/wait/wakeup, readiness interest ops, and deterministic close.
- [ ] **Phase 3**: Implement ByteBuffer/bytes copy helpers with partial-read/write handling and bounded growth; keep primitive/byte-array descriptors explicit.
- [ ] **Phase 4**: Add the used java.nio and java.nio.channels classes/methods/interfaces to Py2APK/stdlib_cache.py _runtime_catalog and add ty-stubs/java/nio.pyi and ty-stubs/java/nio/channels.pyi.
- [ ] **Phase 5**: Run touch Py2APK/stdlib and add tests/test_asyncio_nio.py with compile/catalog tests, unsupported API-level rejection, partial buffer tests, and JVMSelector loopback smoke test gated on JDK/Jasmin.
- [ ] **Phase 6**: Run python3 -m unittest tests.test_asyncio_nio -v, just check, just lint, and the full unit suite; update docs/covered.md, docs/not-covered.md, and ROADMAP.md.
- [ ] **Phase 7**: Run sila facts verify, write goals/nio-transport/evidence.md with Verdict: PASS and Memory Writes, commit with [goal: nio-transport], certify, run sila goals, and hand off.
