# Plan: Add callback-friendly asyncio runtime and background event loop

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for asyncio event loop/callback dispatch; claim the goal and inspect promise-runtime, async-await-advanced, and nio-transport seams.
- [ ] **Phase 2**: Design Py2APK/stdlib/asyncio.py core APIs and lifecycle: current/background loop, lazy daemon start, timer queue, ready queue, selector wait/wakeup, cancellation and error hooks.
- [ ] **Phase 3**: Implement Promise-backed loop submit/create_task/get_running_loop/sleep/call_soon_threadsafe/gather-list helpers and ensure async def invocation from a synchronous UI listener returns without blocking.
- [ ] **Phase 4**: Add the minimal compiler/runtime static-holder or intrinsic support needed for a process loop singleton and any catalog/stub rows; touch Py2APK/stdlib.
- [ ] **Phase 5**: Add tests/test_asyncio_core.py for callback/lambda listener dispatch without async main, lazy startup, sleep/timer ordering, concurrent tasks, gather list form, cancellation, failure propagation, thread-safety, and JVM exit behavior.
- [ ] **Phase 6**: Run python3 -m unittest tests.test_asyncio_core -v, just check, just lint, and full suite; update docs/covered.md, docs/not-covered.md, and ROADMAP.md.
- [ ] **Phase 7**: Run ripwire quality/doc-drift checks, sila facts verify, write evidence with Verdict: PASS and Memory Writes, commit with [goal: asyncio-core], certify, run sila goals, and hand off.
