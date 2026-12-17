# Facts: Add UTF-8 str.encode and bytes search/partition helpers

## Architectural Invariants & Constraints
- str.encode supports UTF-8 aliases already accepted by decode and returns byte[] bytes; reject unsupported encodings, errors modes, and non-literal dynamic encoding arguments in this slice.
- bytes.find returns the Python byte offset or -1 and handles empty needle; bytes.partition returns the Python three-part result (or equivalent tuple record) using byte lengths, including missing-separator behavior; values agree with UTF-8 bytes, not UTF-16 chars.
- Do not change existing bytes.decode semantics; do not import host codecs/re or add dependencies; touch Py2APK/stdlib after helper edits.
- All new Java methods used by stdlib helpers must have exact runtime catalog descriptors and ty-stubs; prevent Java NPE/IndexOutOfBounds from malformed inputs and surface subset errors.
- Use existing boxing/unboxing, requirement checks, and source-located errors; keep quality gates clean and verify with JVM -Xverify:all tests.

## File & Interface Contracts
- Relevant files:
  - `Py2APK/compiler_j/calls.py`
  - `Py2APK/compiler_j/types.py`
  - `Py2APK/compiler_j/expr.py`
  - `Py2APK/stdlib/py2apk.py`
  - `tests/test_bytes_http_helpers.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`

## Git Pin Points
- goal created: `b482a6e`
