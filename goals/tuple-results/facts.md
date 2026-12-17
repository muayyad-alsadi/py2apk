# Facts: Support tuple results and unpack assignment from expressions

## Architectural Invariants & Constraints
- Preserve existing array-backed homogeneous tuple/list behavior and same-length literal swap assignments; heterogeneous tuple values must not be forced into a Java array.
- Lower heterogeneous tuples to deterministic synthetic immutable record/classes with exact JVM field descriptors; do not use Java 16 Record or API-34-only attributes.
- Unpack from calls, awaits, names, and expressions exactly once; evaluate the RHS once, store targets left-to-right with type checks, and reject arity/starred/nested mismatches with source locations.
- Propagate return-annotation element metadata through LocalType and cross-file indexing so callers know each component type; raw/unknown tuple metadata must give a clear error rather than a bad descriptor.
- Keep ordinary function/method/constructor and async/Promise signatures compatible; no regression to generator or for-loop tuple unpacking.
- Verify generated Jasmin with java -Xverify:all in tests when JDK/Jasmin is present and keep quality/doc-drift gates clean.

## File & Interface Contracts
- Relevant files:
  - `Py2APK/compiler_j/module.py`
  - `Py2APK/compiler_j/types.py`
  - `Py2APK/compiler_j/base.py`
  - `Py2APK/compiler_j/calls.py`
  - `Py2APK/compiler_j/indexer.py`
  - `tests/test_tuple_values.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`

## Git Pin Points
- goal created: `b482a6e`
