# Evidence: Support dict merge operators `d1 | d2` and `d1 |= d2`

## Verification

- `Py2APK.__file__`: `/home/alsadi/proj/py2apk/Py2APK/__init__.py`
- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/dict_merge.py`: PASS (CPython == JVM under `-Xverify:all`, 20 lines)
- `tests/test_cli_compile_collections.py` (`Map/putAll`, unsupported dict ops, mixed keys, read-only `@property` rejection): 27/27 PASS
- Full suite (`python3 -m unittest discover -s tests`): 411/411 PASS
- `ripwire . --doc-drift --legend=compact`: 0 drift in `docs/`, `README.md`, `ROADMAP.md`

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "dict-merge-op",
  "prime": {"ran": true},
  "recall": [
    {"query": "dict merge", "matches": 5},
    {"query": "putAll", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_7efa64e7"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_760212c1e412"}
}
```

Verdict: PASS
