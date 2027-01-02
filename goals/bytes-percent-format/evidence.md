# Evidence: Support bytes percent formatting including %b

Verdict: PASS

## Validation Results

- `just check`: PASS; `just lint`: PASS.
- `tests/idioms/bytes_percent_format.py`: 5/5 lines match CPython byte-for-byte on JVM.
- `tests/test_cli_compile_fstring.py`, `tests/test_ast_passes.py`, `tests/test_pythonic_types.py`: PASS.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "bytes-percent-format",
  "prime": {"ran": true},
  "recall": [{"query": "bytes percent format", "matches": 5}],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_95064b42"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_03a10c12b1f6"}
}
```
