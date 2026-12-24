# Evidence: Match CPython `print()` evaluation order and keywords

## Verification

- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/print_eval_order.py`: PASS (CPython == JVM under `-Xverify:all`, 94/94 idioms PASS)
- `just test tests/test_pythonic_types.py tests/test_print_call_and_bytes_text.py tests/test_ast_passes.py`: PASS
- `ripwire . --doc-drift --legend=dict`: 0 drift in `docs/covered.md`, `docs/not-covered.md`, `docs/ast-passes.md`

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "print-eval-order",
  "prime": {"ran": true},
  "recall": [{"query": "print eval order", "matches": 5}],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_243cbcf5"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_10a20d675b72"}
}
```

Verdict: PASS
