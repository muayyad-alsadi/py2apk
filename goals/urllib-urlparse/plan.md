# Plan: Ship urllib.parse.urlparse result fields

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for urlparse fields; claim the goal and inspect current Py2APK/stdlib/urllib/parse.py and its tests.
- [ ] **Phase 2**: Design and implement a typed ParseResult class and urlparse/urlsplit parsing helpers inside Py2APK/stdlib/urllib/parse.py using only the supported subset and existing runtime catalog methods.
- [ ] **Phase 3**: Add field access support needed for parsed.scheme/hostname/port/path/query/fragment; handle default ports, empty query/path, userinfo, and malformed inputs with explicit rejection.
- [ ] **Phase 4**: Update existing compile/stdlib tests for the changed return shape; add tests/test_urlparse.py table cases and JVM runtime checks; touch Py2APK/stdlib.
- [ ] **Phase 5**: Run python3 -m unittest tests.test_urlparse tests.test_cli_compile_stdlib -v, just check, just lint, and full suite; update docs/covered.md, docs/not-covered.md, and ROADMAP.md.
- [ ] **Phase 6**: Run ripwire quality/doc-drift checks, sila facts verify, write evidence with Verdict: PASS and Memory Writes, commit with [goal: urllib-urlparse], certify, run sila goals, and hand off.
