# Facts: Ship urllib.parse.urlparse result fields

## Architectural Invariants & Constraints
- Keep module functions/classes compiling through ensure_stdlib_jasmin against _runtime_catalog; do not import host urllib.parse or re.
- urlparse and urlsplit return result fields with Python-compatible normalization for scheme lowercase, host lowercase, default empty values, query/path/fragment separation, and port parsing; use a documented sentinel/None-safe representation allowed by the current type system.
- Existing quote/urlencode and urlsplit callers/tests must be updated deliberately if return shape changes; do not silently break documented covered behavior.
- Reject malformed ports, invalid bracket/IPv6 forms, non-str inputs, and unsupported attributes with clear source-located errors; keep pure-Python subset limits (no arbitrary *args or **kwargs).
- Add table-driven compile/stdlib tests and JVM runtime tests without external network; touch Py2APK/stdlib and update docs/ROADMAP.

## File & Interface Contracts
- Relevant files:
  - `Py2APK/stdlib/urllib/parse.py`
  - `tests/test_urlparse.py`
  - `tests/test_cli_compile_stdlib.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`

## Git Pin Points
- goal created: `b482a6e`
