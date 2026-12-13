# Evidence: Lower a basic dataclass

Verdict: PASS

## Verification Summary

- `python3 -m unittest discover -s tests -p test_cli_compile_stdlib.py -v`: 21 tests OK (including `DataclassLoweringTests` covering `InventoryItem` with `total_cost`, multiple trailing defaults, negative numeric defaults, `@dataclasses.dataclass`, `@dataclass()`, positional and keyword default omission, cross-file `compile_project` without compiling host `dataclasses.py`, and 11 table-driven rejection cases).
- `python3 -m unittest discover -s tests -q`: 165 tests OK.
- `jasmin-3.0.3-jar-with-dependencies.jar` + `javac` + `java`: assembled `InventoryItem.j`, `Reading.j`, and `Caller.j` and executed `build_default()` (`0.0f`), `build_explicit()` (`15.0f`), `build_kw()` (`0.0f`), and `make_reading()` (`label="temp"`, `offset=-1`, `scale=-0.5f`, `active=true`, `note="ok"`) -> `JVM_DATACLASS_OK`.
- `just check` (`ty check --error-on-warning Py2APK tests`): All checks passed.
- `just lint` (`ruff check .`): 0 errors.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "dataclass-basic",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "dataclass", "matches": 1},
    {"query": "dataclass constructor defaults", "matches": 3}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_34da80b7"}],
  "facts_verify": {
    "exit_code": 1
  },
  "handoff": {
    "id": "hoff_9b05fab4a578"
  }
}
```
