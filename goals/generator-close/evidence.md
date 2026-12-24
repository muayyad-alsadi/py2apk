# Evidence: Support generator `close()`, `aclose()`, `throw()`, and loop cleanup

## Verification

- `Py2APK.__file__`: `/home/alsadi/proj/py2apk/Py2APK/__init__.py`
- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/generator_close.py`: PASS (CPython == JVM under `-Xverify:all`, 68 lines)
- `tests/test_cli_compile_generator.py` & `tests/test_async_generators.py`: PASS
- Full suite (`python3 -m unittest discover -s tests`): 411/411 PASS
- `ripwire . --doc-drift --legend=compact`: 0 drift in `docs/`, `README.md`, `ROADMAP.md`

## Memory Writes

```yaml
# sila/memory-writes/v1
prime:
  timestamp: "2026-12-24T09:27:29Z"
recall:
  - query: "generator close"
    matches: 5
  - query: "GeneratorExit"
    matches: 5
writes:
  - type: case
    id: fact_64df53d5
    files:
      - Py2APK/compiler_j/generators.py
      - Py2APK/compiler_j/async_await.py
      - Py2APK/compiler_j/loops.py
      - Py2APK/stdlib/py2apk.py
      - Py2APK/stdlib/contextlib.py
facts_verify:
  exit_code: 0
  blocks_verified: 225
handoff:
  id: hoff_760212c1e412
```

Verdict: PASS
