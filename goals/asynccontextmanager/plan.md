# Plan: Add contextlib.asynccontextmanager and aclosing

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for asynccontextmanager/aclosing; claim the goal after async-with and async-await-advanced are available and inspect contextlib and async generator lowering.
- [ ] **Phase 2**: Implement @asynccontextmanager recognition and compilation in async_await.py/generators.py/module.py/types.py using one-yield async generator state and awaited enter/exit wrappers.
- [ ] **Phase 3**: Implement aclosing in Py2APK/stdlib/contextlib.py using the sync closing pattern adapted to await aclose and async-with protocol; reject unsupported closers.
- [ ] **Phase 4**: Add tests/test_asynccontextmanager.py covering animation start/stop on success/error, exception suppression, yielded values, aclosing, multiple/managers, and rejection paths; add JVM -Xverify:all gated tests.
- [ ] **Phase 5**: Run python3 -m unittest tests.test_asynccontextmanager -v, just check, just lint, and full suite; update docs/covered.md, docs/not-covered.md, and ROADMAP.md.
- [ ] **Phase 6**: Run ripwire quality/doc-drift checks, sila facts verify, write goals/asynccontextmanager/evidence.md with Verdict: PASS and Memory Writes, commit with [goal: asynccontextmanager], certify, run sila goals, and hand off.
