# Evidence: Support lambda *args/**kwargs, keyword calls, and multi-arity Callable values

Verdict: PASS

## Validation Results

- `just check`: PASS; `just lint`: PASS.
- `tests/idioms/callable_signatures.py`: 4/4 lines match CPython byte-for-byte on JVM.
- `tests/test_cli_compile_lambda.py`, `tests/test_function_defaults.py`, `tests/test_pythonic_types.py`: PASS.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "callable-signatures",
  "prime": {"ran": true},
  "recall": [{"query": "callable signatures varargs kwargs", "matches": 5}],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_95064b42"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_03a10c12b1f6"}
}
```
