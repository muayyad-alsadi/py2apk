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

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "generator-close",
  "prime": {"ran": true},
  "recall": [
    {"query": "generator close", "matches": 5},
    {"query": "GeneratorExit", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_64df53d5"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_760212c1e412"}
}
```

Verdict: PASS
