# Evidence: Fix chained assignment of mutable containers (`a = b = [1]`, `[]`, `{}`, `set()`)

## Verification

- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/chained_list_assign.py`: PASS (CPython == JVM under `-Xverify:all`, 94/94 idioms PASS)
- `just test tests/test_pythonic_types.py tests/test_ast_passes.py tests/test_writer_scans.py tests/test_cli_compile_collections.py`: PASS
- `ripwire . --doc-drift --legend=dict`: 0 drift in `docs/covered.md`, `docs/not-covered.md`, `docs/ast-passes.md`

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "chained-list-assign",
  "prime": {"ran": true},
  "recall": [{"query": "chained list assign", "matches": 5}],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_b59e268d"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_10a20d675b72"}
}
```

Verdict: PASS
