# Evidence: Deepen compiler and stdlib hotspots and extract list promotion

Verdict: PASS

## Implementation Summary

- **Phase 0 (`302b7d2`, Baseline & parity guards)**:
  - Claimed `refactor-compiler-hotspots`, confirmed `refactor-zero-cycles`
    closed, ran `sila prime` and `sila recall "hotspot refactor calls module infer"`.
  - Captured `PYTHONHASHSEED=0 just jasmin-snapshot` and a temporary copy of
    `~/.cache/py2apk/stdlib_j/` `.j` files.
  - Added JVM-vs-CPython parity tests in `tests/test_cli_compile_fstring.py`
    (NaN / +/-infinity with `+`, space, width, `010`, `,`, `%`, `E`,
    alignment, and `z` with `-0.0` / small negatives) and
    `tests/test_cli_compile_stdlib.py` (`parse_float` error cases).
- **Phase 1 (`f2977a4`, Card 2 — `calls.py` and `module.py`)**:
  - Split `_emit_print_call` and `_hold_source_arguments` in
    `Py2APK/compiler_j/calls.py`, and `_compile_class` and
    `_build_callable_signature` in `Py2APK/compiler_j/module.py`, preserving
    0 Jasmin diffs across all 594 checked files.
- **Phase 2 (`1fb4a12`, Card 4 — `stdlib/py2apk.py`)**:
  - Added shared sign and alignment helpers (`_fmt_sign_prefix`,
    `_fmt_pad_aligned`) reused by `_fmt_float_core`, `fmt_int`, `_fmt_long`,
    and `_format_char_spec`, merged NaN/infinity handling without tuple
    returns, and split `_fmt_float_core` and `parse_float`.
  - Rebuilt stdlib cache (`touch Py2APK/stdlib`) and verified only edited
    functions and new helpers changed in `~/.cache/py2apk/stdlib_j/`.
- **Phase 3 (`070b6e0`, `4c6599b`, Card 3 — `ast_util.py` and `list_promotion.py`)**:
  - **3a (`070b6e0`)**: Extracted shared leaf AST helpers into
    `Py2APK/compiler_j/ast_util.py` and fixed-point list promotion into
    `Py2APK/compiler_j/list_promotion.py` with zero imports from `infer.py`,
    updating `infer.py`, `indexer.py`, `module.py`, `cli_compile.py`, and
    `generators.py` with 0 Jasmin diffs and 0 cycles.
  - **3b (`4c6599b`)**: Split `_scan_grown_scope`,
    `compute_promoted_list_params`, `_scan_list_item`, and
    `_resolve_call_targets` in `Py2APK/compiler_j/list_promotion.py` below
    `ccx 15` with 0 Jasmin diffs across 594 files.
- **Phase 4 (Verification & docs)**:
  - Deleted `.py2apk/jasmin-baseline.json` and confirmed no temporary stdlib
    `.j` copy remains.
  - Updated Cards 2, 3, and 4 status in `docs/diagram.md` and
    `docs/diagram.html` with 0 drift on `docs/diagram.md`.

## Measured Before vs After (`ccx`)

| Symbol | File | Before `ccx` | After `ccx` |
|---|---|---:|---:|
| `_emit_print_call` | `Py2APK/compiler_j/calls.py` | 55 | **3** |
| `_hold_source_arguments` | `Py2APK/compiler_j/calls.py` | 30 | **13** |
| `_compile_class` | `Py2APK/compiler_j/module.py` | 44 | **5** |
| `_build_callable_signature` | `Py2APK/compiler_j/module.py` | 27 | **3** |
| `_fmt_float_core` | `Py2APK/stdlib/py2apk.py` | 53 | **7** |
| `parse_float` | `Py2APK/stdlib/py2apk.py` | 31 | **10** |
| `fmt_int` | `Py2APK/stdlib/py2apk.py` | 18 | **11** |
| `_fmt_long` | `Py2APK/stdlib/py2apk.py` | 17 | **10** |
| `_scan_grown_scope` | `Py2APK/compiler_j/list_promotion.py` | 53 | **2** |
| `compute_promoted_list_params` | `Py2APK/compiler_j/list_promotion.py` | 46 | **5** |
| `_scan_list_item` | `Py2APK/compiler_j/list_promotion.py` | 43 | **13** |
| `_resolve_call_targets` | `Py2APK/compiler_j/list_promotion.py` | 36 | **2** |

## Verification Results

- `just check` (`ty check --error-on-warning Py2APK tests`): PASS
- `just lint` (`ruff check .`): PASS
- `PYTHONHASHSEED=0 just jasmin-diff`: `Jasmin diff OK: 594 files checked (0 allowlisted)`
- `ripwire . --report`: `Dependency cycles (showing 0 of 0)`
- `ripwire . --edit-check` on all 11 moved/refactored symbols: `status="unchanged"`
- `ripwire . --doc-drift --legend=dict`: 0 drift in `docs/diagram.md`
- Targeted tests (`just test tests/test_list_param_alias.py tests/test_cli_compile_collections.py tests/test_cli_compile_command.py tests/test_pythonic_types.py tests/test_ast_passes.py tests/test_cli_compile_stdlib.py tests/test_import_cycles.py`): `7 files, 0 failed`
- `sila clean --repo --dry-run`: 0 goal artifacts

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "refactor-compiler-hotspots",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "hotspot refactor calls module infer", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [
    {"id": "fact_c66dc8ea"}
  ],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_fa613fba5f30"
  }
}
```
