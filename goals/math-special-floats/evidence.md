# Evidence: Support non-finite floats, Python float text, and math predicates

## Verification

- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/math_special_floats.py`: PASS (CPython == JVM under `-Xverify:all`, 94/94 idioms PASS)
- `just test tests/test_pythonic_types.py tests/test_ast_passes.py tests/test_print_call_and_bytes_text.py tests/test_cli_compile_fstring.py tests/test_templates_compile.py`: PASS
- `ripwire . --doc-drift --legend=dict`: 0 drift in `docs/covered.md`, `docs/not-covered.md`, `docs/ast-passes.md`

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "math-special-floats",
  "prime": {"ran": true},
  "recall": [{"query": "inf nan Double isinf", "matches": 5}],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_243cbcf5"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_10a20d675b72"}
}
```

Verdict: PASS
