# Plan: Support None and object defaults for parameters

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for None/object defaults; claim the goal and inspect function-defaults metadata and call ordering.
- [ ] **Phase 2**: Extend default validation/metadata to accept literal None for reference/object annotations while rejecting other non-literal or mismatched defaults.
- [ ] **Phase 3**: Update call-site argument resolution and JVM default pushing (aconst_null for None) for functions/methods/constructors, including cross-file callers.
- [ ] **Phase 4**: Add tests/test_optional_defaults.py covering omitted ssl-like object defaults, positional/keyword forms, cross-file, constructor/method defaults, and rejection cases.
- [ ] **Phase 5**: Run python3 -m unittest tests.test_optional_defaults -v, just check, just lint, and full suite; update docs/covered.md, docs/not-covered.md, and ROADMAP.md.
- [ ] **Phase 6**: Run ripwire quality/doc-drift checks, sila facts verify, write evidence with Verdict: PASS and Memory Writes, commit with [goal: optional-defaults], certify, run sila goals, and hand off.
