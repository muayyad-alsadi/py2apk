# Evidence: Support `next()`, `iter()`, and PEP 479 generator exhaustion

## Verification

- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/builtin_next.py`: PASS (CPython == JVM under `-Xverify:all`, 94/94 idioms PASS)
- `tests/test_builtin_next.py`: PASS
- `ripwire . --doc-drift --legend=dict`: 0 drift in `docs/covered.md`, `docs/not-covered.md`, `docs/ast-passes.md`

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "builtin-next",
  "prime": {"ran": true},
  "recall": [{"query": "builtin next iterator", "matches": 5}],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_243cbcf5"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_10a20d675b72"}
}
```

Verdict: PASS
