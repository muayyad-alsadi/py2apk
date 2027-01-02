# Evidence: Support runtime format templates, *args/**kwargs in str.format, and dynamic tuple % args

Verdict: PASS

## Validation Results

- `just check`: PASS; `just lint`: PASS.
- `tests/idioms/runtime_format_templates.py`: 5/5 lines match CPython byte-for-byte on JVM.
- `tests/test_cli_compile_fstring.py`, `tests/test_ast_passes.py`, `tests/test_pythonic_types.py`: PASS.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "runtime-format-templates",
  "prime": {"ran": true},
  "recall": [{"query": "runtime format templates", "matches": 5}],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_95064b42"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_03a10c12b1f6"}
}
```
