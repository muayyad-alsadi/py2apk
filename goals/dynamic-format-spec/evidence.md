# Evidence: Support dynamic and composed format specs and fix format helper bugs

## Verification

- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/dynamic_format_spec.py`: PASS (CPython == JVM under `-Xverify:all`, 94/94 idioms PASS)
- `just test tests/test_ast_passes.py tests/test_cli_compile_fstring.py tests/test_pythonic_types.py`: PASS
- `ripwire . --doc-drift --legend=dict`: 0 drift in `docs/covered.md`, `docs/not-covered.md`, `docs/ast-passes.md`

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "dynamic-format-spec",
  "prime": {"ran": true},
  "recall": [{"query": "format spec format_value", "matches": 5}],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_243cbcf5"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_10a20d675b72"}
}
```

Verdict: PASS
