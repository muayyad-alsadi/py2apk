# Evidence: Support cross-module mutable globals

Verdict: PASS

## Validation Results

- `just check`: PASS; `just lint`: PASS.
- `test_cross_module_globals_jvm_parity` in `tests/test_ast_passes.py`: 4/4 lines match CPython byte-for-byte on JVM (`shared.count += 5`, `shared.bump()`, and `from shared import count; global count; count = 99`).

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "cross-module-globals",
  "prime": {"ran": true},
  "recall": [{"query": "cross module globals", "matches": 5}],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_95064b42"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_03a10c12b1f6"}
}
```
