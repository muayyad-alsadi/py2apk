# Evidence: Fix runtime None slice bounds (a[:n] where n is int | None)

Verdict: PASS

## Validation Results

- `just check`: PASS; `just lint`: PASS.
- `tests/idioms/optional_slice_bounds.py`: 6/6 lines match CPython byte-for-byte on JVM.
- `tests/test_cli_compile_collections.py`, `tests/test_pythonic_types.py`: PASS.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "optional-slice-bounds",
  "prime": {"ran": true},
  "recall": [{"query": "optional slice bounds", "matches": 5}],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_95064b42"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_03a10c12b1f6"}
}
```
