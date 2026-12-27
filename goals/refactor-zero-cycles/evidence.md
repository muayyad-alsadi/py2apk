# Evidence: Eliminate dependency cycles in compiler passes and test helpers

Verdict: PASS

## Summary

- **Phase 0 (HEAD stabilization, commit `7afcef9`)**:
  - Sorted `var_caps[s]` by `(c[0].depth, c[1])` in `_select_boxed_vars`
    (`Py2APK/compiler_j/passes/closures.py`) and added multi-process
    `PYTHONHASHSEED` determinism test in `tests/test_ast_passes.py`.
  - Scoped `wanted_items[id(node)]` to node lifetime via `_with_wanted_items`
    in `Py2APK/compiler_j/containers.py` and added 10-run GC determinism
    regression test for `sequence_ordering` in `tests/test_pythonic_types.py`.
  - Verified `invokestatic Host/fetch$plain(II)I` is intended for plain async
    calls and updated `tests/test_function_defaults.py`.
  - Confirmed `PYTHONHASHSEED=0 just jasmin-snapshot` and repeated
    `PYTHONHASHSEED=0 just jasmin-diff` report 0 diffs across 594 files.
- **Phase 1 (Break 8-file `passes/` cycle)**:
  - Extracted `Ctx`, `Processor`, `_PROCESSORS`, `_DISABLED`,
    `_PROCESSOR_NAMES`, `_module_has_import`, `Predicate`, `Transform`,
    `register_processor`, `processor_names`, and `processor_off` into leaf
    `Py2APK/compiler_j/passes/registry.py`.
  - Re-exported the public API via `__all__` in
    `Py2APK/compiler_j/passes/__init__.py`, moved all 7 pass imports to the
    top, and removed all 7 `# noqa: E402` comments.
  - Updated all 7 pass modules to import `Ctx` from
    `Py2APK.compiler_j.passes.registry` under `if TYPE_CHECKING:`.
  - Added `test_registry_leaf_reexports_and_has_no_sibling_imports` in
    `tests/test_ast_passes.py`.
- **Phase 2 (Break hidden runtime cycle)**:
  - Moved `Py2APK/compiler_j/passes/call_forms.py` to
    `Py2APK/compiler_j/call_forms.py`.
  - Promoted lazy imports in `Py2APK/compiler_j/types.py` to top-level and
    updated `module.py`, `indexer.py`, `async_await.py`, `generators.py`, and
    `passes/__init__.py`.
- **Phase 3 (Break 2-file test cycle and add cycle guard)**:
  - Moved `_find_jvm_tools` and `import shutil` from
    `tests/test_print_call_and_bytes_text.py` into `tests/_compile_helpers.py`,
    updated all 12 caller test files directly, and replaced all 5 duplicated
    JVM tool lookups (`test_byte_slice.py`, `test_gzip_decompress.py`,
    `test_cli_compile_fstring.py`, and two in `test_cli_compile_stdlib.py`).
  - Added stdlib-only `tests/test_import_cycles.py` checking top-level, lazy,
    `TYPE_CHECKING`, and non-ancestor package `__init__` edges.
- **Phase 4 (Docs & verification)**:
  - Updated `docs/ast-passes.md`, `docs/diagram.md`, and `docs/diagram.html`.

## Verification

- `just check` (`ty check --error-on-warning Py2APK tests`): PASS
- `just lint` (`ruff check .`): PASS
- `just test tests/test_import_cycles.py tests/test_ast_passes.py tests/test_print_call_and_bytes_text.py tests/test_byte_slice.py tests/test_gzip_decompress.py`: PASS (`5 files, 0 failed`)
- `PYTHONPATH=tests python3 -m unittest -v tests/test_function_defaults.py -k test_wrapper_regressions`: PASS
- `PYTHONPATH=tests python3 -m unittest -v tests/test_pythonic_types.py -k test_sequence_ordering_wanted_items_deterministic`: PASS
- `PYTHONHASHSEED=0 just jasmin-diff`: PASS (`594 files checked, 0 allowlisted`, `.py2apk/jasmin-baseline.json` removed after verification)
- `processor_names()`: unchanged (38 processors in identical order)
- `ripwire . --report`: `0 of 0` dependency cycles (`none found over the resolved edges`)
- `ripwire . --doc-drift --legend=dict`: 0 drift on all touched `docs/` files
- `ripwire . --quality-delta=c972b88.. --format=lines`: `gating=0`
- `sila facts verify`: exit code 0 (`319 / 319 blocks verified`, 0 violation delta)
- `sila clean --repo --dry-run`: no goal-created artifacts (only `.ruff_cache` and `__pycache__`)

## Disclosure

- `Py2APK/compiler_j/passes/call_forms.py` is intentionally absent on disk:
  Phase 2 moved it via 100% rename to `Py2APK/compiler_j/call_forms.py` to
  break the hidden runtime cycle through `passes/__init__.py`.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "refactor-zero-cycles",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "dependency cycles compiler passes TYPE_CHECKING", "matches": 5},
    {"query": "passes registry cycle", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [
    {"id": "fact_8dedf89c"}
  ],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_f3c412c7b71d"
  }
}
```
