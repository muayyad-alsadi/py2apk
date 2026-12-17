# Plan: Support async with and async context managers

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for async with/__aenter__/__aexit__; claim the goal and inspect synchronous with, exceptions, and async lowering.
- [ ] **Phase 2**: Add ast.AsyncWith dispatch and lowering in async_await.py/exceptions.py with async-context evaluation, awaited __aenter__/__aexit__, target binding, exception capture, and suppression semantics.
- [ ] **Phase 3**: Add AsyncContextManager metadata/import handling and protocol checks in module.py/indexer.py/types.py; reject async with outside async definitions and malformed user managers.
- [ ] **Phase 4**: Support single and multiple async with items (sequential entry and reverse exit) without changing synchronous with behavior; ensure finally cleanup survives return/break/continue/raise.
- [ ] **Phase 5**: Add tests/test_async_with.py with compile table cases, animation start/stop success/failure proof, exception suppression, return/break/continue, multiple items, and rejection cases; add JVM -Xverify:all round trips gated on JDK/Jasmin.
- [ ] **Phase 6**: Run python3 -m unittest tests.test_async_with -v, just check, just lint, and full suite; update docs/covered.md, docs/not-covered.md, and ROADMAP.md.
- [ ] **Phase 7**: Run ripwire quality/doc-drift checks, sila facts verify, write goals/async-with/evidence.md with Verdict: PASS and Memory Writes, commit with [goal: async-with], certify, run sila goals, and hand off.
