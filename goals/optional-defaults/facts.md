# Facts: Support None and object defaults for parameters

## Architectural Invariants & Constraints
- Defaults remain literal constants or None only; no arbitrary expressions, mutable list/dict/set defaults, or hidden runtime initialization.
- None is accepted only for reference/object/interface/body-compatible annotations; still reject mismatched primitive defaults and reject required parameters after defaults.
- Record defaults for functions, methods, and constructors in LocalType/signature metadata for same-file and cross-file callers; fill omitted positional and keyword arguments at call sites without changing argument evaluation order.
- Keep existing function-defaults scalar behavior and dataclass constructor defaults intact; preserve arity, duplicate/unknown keyword, and missing-required error paths.
- Add table-driven compile and JVM tests bounded to the subset; update docs and ROADMAP.

## File & Interface Contracts
- Relevant files:
  - `Py2APK/compiler_j/types.py`
  - `Py2APK/compiler_j/module.py`
  - `Py2APK/compiler_j/indexer.py`
  - `Py2APK/compiler_j/calls.py`
  - `tests/test_optional_defaults.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`

## Git Pin Points
- goal created: `b482a6e`
