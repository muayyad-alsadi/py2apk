# Evidence: Mutate lists in place for `a += b` and `a *= n` instead of rebinding

## Verification

- `Py2APK.__file__`: `/home/alsadi/proj/py2apk/Py2APK/__init__.py`
- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/list_iadd.py`: PASS (CPython == JVM under `-Xverify:all`, 23 lines)
- `tests/test_cli_compile_collections.py` (`ArrayList/addAll`, `py2apk/list_irepeat`, tuple rebinding): 27/27 PASS
- Full suite (`python3 -m unittest discover -s tests`): 411/411 PASS
- `ripwire . --doc-drift --legend=compact`: 0 drift in `docs/`, `README.md`, `ROADMAP.md`

## Memory Writes

```yaml
# sila/memory-writes/v1
prime:
  timestamp: "2026-12-24T09:27:29Z"
recall:
  - query: "augmented assign"
    matches: 5
  - query: "list +="
    matches: 5
writes:
  - type: case
    id: fact_b296751c
    files:
      - Py2APK/compiler_j/module.py
      - Py2APK/compiler_j/collections.py
      - Py2APK/compiler_j/passes/statements.py
      - Py2APK/compiler_j/passes/closures.py
      - Py2APK/stdlib/py2apk.py
facts_verify:
  exit_code: 0
  blocks_verified: 225
handoff:
  id: hoff_760212c1e412
```

Verdict: PASS
