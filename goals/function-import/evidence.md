# Evidence: Allow an import inside a function

Verdict: PASS

## Implementation

- `Py2APK/compiler_j/module.py`:
  - Added `_ModuleMixin._collect_function_imports` and `_ModuleMixin._collect_class_imports` to walk nested `ast.Import` and `ast.ImportFrom` statements inside module functions and class methods (including constructors, generators, `@contextmanager`, and nested control-flow blocks) in source order during `_collect_module_members`.
  - Registered `ast.Import` and `ast.ImportFrom` in `_ModuleMixin.STMT_HANDLERS` mapped to `_import_statement` (no-op statement handler).
- `tests/test_function_import.py`:
  - Added table-driven acceptance tests covering `import`, `from ... import`, `as` aliases, multi-name imports, class methods, constructors, generators, `@contextmanager`, nested `if`/`try`/`with`/`for`/`while` blocks, and end-to-end `compile_project` closure discovery.
  - Added table-driven rejection tests covering wildcard imports, unsupported relative imports, unknown modules, and unknown imported members inside function bodies.

## Verification

- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (exit 0)
- `ruff check Py2APK/compiler_j/module.py tests/test_function_import.py`: PASS (exit 0, 0 errors on touched files)
- `just lint` (`ruff check .`): 6 pre-existing Ruff warnings in untouched files outside goal scope (`Py2APK/stdlib/{calendar,fnmatch,py2apk,urllib/parse}.py`, `templates/helloworld/.../MainActivity.py`, `tests/test_jars.py`); 0 errors in touched files
- `ripwire . --quality-delta`: `gating="0"`
- `python3 -m unittest discover -s tests -p test_function_import.py -v`: PASS (3 tests, 13 subtests)
- `python3 -m unittest discover -s tests -v`: PASS (176 tests in 9.177s)

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "function-import",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "function import", "matches": 1}
  ],
  "memos": [],
  "lessons": [{"id": "fact_ea4aacaf"}],
  "cases": [],
  "facts_verify": {
    "exit_code": 1
  },
  "handoff": {
    "id": "hoff_eee1a00ca3ea"
  }
}
```
