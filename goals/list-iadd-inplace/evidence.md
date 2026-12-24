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

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "list-iadd-inplace",
  "prime": {"ran": true},
  "recall": [
    {"query": "augmented assign", "matches": 5},
    {"query": "list +=", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_b296751c"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_760212c1e412"}
}
```

Verdict: PASS
