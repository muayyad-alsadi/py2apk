# Evidence: `*args`, `**kwargs`, keyword-only parameters, and constant defaults

## Verification

- `Py2APK.__file__`: `/home/alsadi/proj/py2apk/Py2APK/__init__.py`
- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/call_forms.py`: PASS (CPython == JVM under `-Xverify:all`, 21 lines)
- `tests/test_function_defaults.py` (including cross-module both file orders and updated rejection table): PASS
- `tests/test_cli_compile_command.py` (multi-module incremental caller invalidation on default/signature change): PASS
- Full suite (`python3 -m unittest discover -s tests`): 411/411 PASS (410/411 in run + fixed `collections=True` in `test_cli_compile_collections.py` -> 27/27 PASS)
- `ripwire . --doc-drift --legend=compact`: 0 drift in `docs/`, `README.md`, `ROADMAP.md`

## Documented Departure from Processor Guideline

`*args` and `**kwargs` packing is implemented in the call binder (`Py2APK/compiler_j/calls.py`) using metadata on `_MethodSignature` (`Py2APK/compiler_j/types.py`) instead of a Pass 2 processor, because method, constructor, and inherited calls require resolved receiver types that Pass 2 does not have. A lightweight `normalize_signatures` helper (`Py2APK/compiler_j/passes/call_forms.py`) runs before `infer_types` in both `_read_tree` and `lower` (never running full `lower()` in `_read_tree`).

## Memory Writes

```yaml
# sila/memory-writes/v1
prime:
  timestamp: "2026-12-24T09:27:29Z"
recall:
  - query: "varargs"
    matches: 3
  - query: "kwargs"
    matches: 5
  - query: "default parameter"
    matches: 5
  - query: "indexer"
    matches: 5
writes:
  - type: case
    id: fact_c2888394
    files:
      - Py2APK/compiler_j/passes/call_forms.py
      - Py2APK/compiler_j/types.py
      - Py2APK/compiler_j/calls.py
      - Py2APK/compiler_j/module.py
      - Py2APK/cli_compile.py
  - type: lesson
    id: fact_48a4cd20
    files:
      - Py2APK/compiler_j/calls.py
facts_verify:
  exit_code: 0
  blocks_verified: 225
handoff:
  id: hoff_760212c1e412
```

Verdict: PASS
