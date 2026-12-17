# Plan: Add UTF-8 str.encode and bytes search/partition helpers

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for str.encode and bytes.partition; claim the goal and inspect bytes/string lowering paths.
- [ ] **Phase 2**: Implement str.encode('utf-8') lowering and helper behavior using CharsetDecoder/UTF-8-compatible Java calls, including accepted aliases and rejection paths.
- [ ] **Phase 3**: Implement bytes.find and bytes.partition lowering and any needed helper methods, using tuple-results for the three-part return and preserving exact byte offsets.
- [ ] **Phase 4**: Add or update runtime catalog/stub rows if new Java methods are used; touch Py2APK/stdlib.
- [ ] **Phase 5**: Add tests/test_bytes_http_helpers.py with compile table, rejection table, unicode/empty/missing-separator/no-match cases, and JVM -Xverify:all round trips.
- [ ] **Phase 6**: Run python3 -m unittest tests.test_bytes_http_helpers -v, just check, just lint, and full suite; update docs/covered.md, docs/not-covered.md, and ROADMAP.md.
- [ ] **Phase 7**: Run ripwire quality/doc-drift checks, sila facts verify, write evidence with Verdict: PASS and Memory Writes, commit with [goal: bytes-http-helpers], certify, run sila goals, and hand off.
