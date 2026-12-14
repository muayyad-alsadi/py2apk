# Evidence: Lower module-level constants

Verdict: PASS

## Verification Summary

- `python3 -m unittest discover -s tests -p test_cli_compile_stdlib.py -v`: 29 tests OK (including `ModuleConstantsTests` covering constants-only modules, constants + class modules, same-module reads, `mod.NAME`, `from mod import NAME`, `from mod import NAME as ALIAS`, all 5 types `int`/`bool`/`float`/`str`/`bytes` including negative numeric literals, 9 table-driven rejection cases, and real JVM round-trip).
- `test_jvm_round_trip_module_constants`: assembled `consts.j` and `reader.j` with `jasmin-3.0.3` (asserting empty stderr), compiled `Driver.java` with `javac`, and ran `java -Xverify:all Driver` verifying `<clinit>`, `.field public static final`, `putstatic`, `getstatic`, float arithmetic, same-module reads, and `bytes` array values -> `JVM_CONST_OK`.
- `python3 -m unittest discover -s tests -q`: 173 tests OK.
- `just check` (`ty check --error-on-warning Py2APK tests`): All checks passed.
- `ruff check Py2APK/compiler_j/types.py Py2APK/compiler_j/indexer.py Py2APK/compiler_j/base.py Py2APK/compiler_j/module.py Py2APK/compiler_j/calls.py tests/test_cli_compile_stdlib.py`: All checks passed. (Note: `just lint` reports pre-existing errors in unrelated files outside this goal's charter.)
- `ripwire . --doc-drift --legend=compact`: 0 drift in `docs/covered.md`, `docs/not-covered.md`, and `goals/module-constants/`.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "module-constants",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "module constants static field clinit", "matches": 5},
    {"query": "LocalType indexer static fields", "matches": 5}
  ],
  "memos": [],
  "lessons": [{"id": "fact_d5750e08"}],
  "cases": [{"id": "fact_52121f4b"}],
  "facts_verify": {
    "exit_code": 1
  },
  "handoff": {
    "id": "hoff_c8376fa57edd"
  }
}
```
