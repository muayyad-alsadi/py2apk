# Evidence: Dump and load a dataclass as JSON

Verdict: PASS

## Verification Summary

- `python3 -m unittest discover -s tests -p test_cli_compile_stdlib.py -v`: 25 tests OK (including `JsonValuesLoweringTests` covering `json.dumps`, `from json import dumps`, optional `indent: int`, scalar `str`/`int`/`float`/`bool` dumps, synthesized `<Dataclass>.from_json`, cross-file `compile_project`, `ensure_stdlib_jasmin()` on `Py2APK/stdlib/json.py`, and 8 table-driven rejection cases).
- `test_jvm_round_trip_with_json_shim`: compiled `org.json.JSONObject` test shim with `javac`, assembled `InventoryItem.j` and `Caller.j` with `jasmin-3.0.3`, and ran `java -Xverify:all Driver` verifying round-trip `dumps` -> `from_json` across all 4 field types, omitted and `null` optional fields, `indent=2`, and scalar dumps -> `JVM_JSON_OK`.
- `python3 -m unittest discover -s tests -q`: 169 tests OK.
- `just check` (`ty check --error-on-warning Py2APK tests`): All checks passed.
- `ruff check Py2APK/stdlib/json.py Py2APK/compiler_j/types.py Py2APK/compiler_j/indexer.py Py2APK/compiler_j/module.py Py2APK/compiler_j/calls.py tests/test_cli_compile_stdlib.py`: All checks passed. (Note: `just lint` reports 6 pre-existing errors in unrelated files outside this goal's charter.)
- `ripwire . --doc-drift --legend=compact`: 0 drift in `docs/covered.md`, `docs/not-covered.md`, and `goals/json-values/`.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "json-values",
  "prime": {
    "ran": true,
    "timestamp": "2026-12-14T10:15:34Z"
  },
  "recall": [
    {"query": "org.json JSONObject", "matches": 1},
    {"query": "invokestatic local method", "matches": 0},
    {"query": "stdlib_cache", "matches": 0}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_29039150"}],
  "facts_verify": {
    "exit_code": 1,
    "violation_delta": 0
  },
  "handoff": {
    "id": "hoff_b4b93072fbee"
  }
}
```
