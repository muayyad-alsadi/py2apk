# Plan: Support tuple results and unpack assignment from expressions

## Execution Steps
- [ ] **Phase 1**: Run sila prime and sila recall for heterogeneous tuple results; claim the goal and inspect tuple/list metadata and unpack paths.
- [ ] **Phase 2**: Add a tuple value/type representation and metadata for returned/assigned tuples, homogeneous and heterogeneous, with deterministic synthetic class naming and field descriptors.
- [ ] **Phase 3**: Extend return/expression lowering to construct and return tuple values, including from async/await expressions and standard-library helpers.
- [ ] **Phase 4**: Extend unpack assignment lowering to accept arbitrary RHS expressions once and store each target with its inferred/annotated type; reject starred/nested mismatches cleanly.
- [ ] **Phase 5**: Update project indexing/type annotations and cross-file call metadata for tuple-returning functions/methods; keep existing array-backed tuple literals and for-loop unpacking working.
- [ ] **Phase 6**: Add tests/test_tuple_values.py covering homogeneous and heterogeneous tuple literals/returns/unpacks, await results, cross-file calls, single evaluation, arity/type errors, and JVM -Xverify:all round trip; run just check, just lint, and full suite.
- [ ] **Phase 7**: Update docs/covered.md, docs/not-covered.md, and ROADMAP.md; run ripwire doc-drift/quality checks, sila facts verify, write evidence with Verdict: PASS and Memory Writes, commit with [goal: tuple-results], certify, run sila goals, and hand off.
