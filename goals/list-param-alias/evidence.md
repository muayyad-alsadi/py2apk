# Evidence: Preserve aliasing when passing lists to mutating `list[T]` parameters

## Verification

- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/list_param_alias.py`: PASS (CPython == JVM under `-Xverify:all`, 94/94 idioms PASS)
- `tests/test_list_param_alias.py` and `tests/test_templates_compile.py`: PASS
- `ripwire . --doc-drift --legend=dict`: 0 drift in `docs/covered.md`, `docs/not-covered.md`, `docs/ast-passes.md`

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "list-param-alias",
  "prime": {"ran": true},
  "recall": [{"query": "list param alias ArrayList", "matches": 5}],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_b59e268d"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_10a20d675b72"}
}
```

Verdict: PASS
