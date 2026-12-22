# Evidence: Untyped function scans move to pass 2

Verdict: PASS

## Implementation Summary

- **Phase 1 (baseline check & test harness, commit `064e2d4`):** Fixed
  `just jasmin-snapshot` and `just jasmin-diff` in `justfile` to prepend
  `"."` to `sys.path` and print `Py2APK.__file__` so both always test the
  working tree instead of `site-packages`. Verified `just jasmin-diff`
  catches a real scan mutation and reverts cleanly. Added
  `tests/test_writer_scans.py` with refused-program tests and
  `format_function_facts`.
- **Phase 2 (`_non_final_names` -> pass 2, commit `03e971d`):** Added
  `Py2APK/compiler_j/passes/facts.py` with frozen `FunctionFacts`,
  `get_function_facts`, and the `function_facts` processor registered
  last in `Py2APK/compiler_j/passes/__init__.py`. Removed
  `non_final_locals` from `base.py` and all save/restore sites
  (`ripwire . --grep="non_final_locals"` has 0 hits in `Py2APK/`). Added
  registration-order, double-pass idempotence, `processor_off`, and
  per-function isolation tests.
- **Phase 3 (untyped list scans & field list marks, commit `48e04f6`):**
  Moved `_note_list_assignments`, `_note_list_uses`, `_captured_names`,
  `_changed_names`, and `GROW_METHODS` into `passes/facts.py`. Marked
  inline field list literals directly on `ast.List` nodes (`is_field_list`)
  and removed `field_list_ids` from `base.py`, `collections.py`,
  `async_await.py`, and `generators.py`
  (`ripwire . --grep="field_list_ids"` has 0 hits in `Py2APK/`).
- **Phase 4 (`_unclear_names` & `_BodyScanState`, commit `f28d04a`):**
  Moved `_unclear_names` into `passes/facts.py` (`FunctionFacts.unclear_names`).
  Packed `mutable_lists` and `local_hints` into `_BodyScanState` on
  `_CompilerCore` (`base.py`), unifying save/restore to a single swap in
  `module.py`, `async_await.py`, and `generators.py` (`_context_body` and
  `_compile_generator_body`), fixing the missing `local_hints`
  save/restore in `_compile_async_method`. Added async `local_hints`
  isolation test.
- **Phase 5 (five scan bug fixes, commit `73b8df0`):** Extended
  `_note_list_assignments` via `_nested_stmt_lists` to descend into
  `try`, `with`, `async with`, `async for`, and `match` bodies. Wired
  `_classify_lists` (and `_hint_locals`) into `_context_body` in
  `generators.py`. Added `tests/idioms/writer_scans.py` covering all
  five fixed cases.
- **Phase 6 (docs & verification):** Updated `docs/ast-passes.md` to
  document `function_facts`, its last-position invariant, attached facts
  vs `ast.unparse`, and Rule 1's function-subtree scope.

## Why `_accepts_list_array` and `_walk_types` Stay in the Writer

- `_accepts_list_array` (`Py2APK/compiler_j/collections.py`) calls
  `_signature_for_call` and `_preview_type`, which require live writer
  state (`preview_locals`, `class_internal`, `imports`, `project`, and
  `JarCatalog` overload lookup).
- `_walk_types` (`Py2APK/compiler_j/hints.py`) uses `_type_of`,
  `_declare`, `_inner_scope`, and `method_result` to resolve local types
  with full JVM descriptor compatibility.
- Keeping these typed decisions in the writer while collecting untyped
  facts in pass 2 avoids duplicating the type engine in pass 2 and keeps
  per-body typed state isolated in one `_BodyScanState` object.

## Jasmin Diff Verification

Baseline captured on the working tree (`just jasmin-snapshot`: 218
normalized `.j` files across all existing `tests/idioms` and templates).

- Phase 2 (`_non_final_names` -> `function_facts`): `0` diffs across 218 files.
- Phase 3 (untyped list scans & `is_field_list`): `0` diffs across 218 files.
- Phase 4 (`_unclear_names` & `_BodyScanState`): `0` diffs across 218 files.
- Phase 5 (five scan bug fixes): `0` diffs across all 218 existing baseline files.

## Validation Results

- `just check`: PASS (`ty check --error-on-warning Py2APK tests`).
- `just lint`: PASS (`ruff check .`).
- `ripwire . --quality-delta --legend=compact`: PASS (0 gating regressions).
- `ripwire . --doc-drift --legend=compact`: `docs/ast-passes.md` has `drift="0"`.
- `python3 -m unittest discover -s tests -p test_writer_scans.py -v`: 8/8 PASS.
- `python3 -m unittest discover -s tests -p test_ast_passes.py -v`: 10/10 PASS.
- `python3 -m unittest discover -s tests -p test_pythonic_types.py -v`: 2/2 PASS (all idioms including `tests/idioms/writer_scans.py` match CPython on JVM).
- Full test suite (`python3 -m unittest discover -s tests -v`): 381/390 PASS in `429.7s` (7m10s, exceeds 5 min); 8 failures are pre-existing `ty` `unused-awaitable` -> `unused-coroutine` renamed-rule warnings in untouched `templates/*/pyproject.toml`, and 1 failure (`test_real_connect_timeout_is_connect_timeout`) is an unrelated live-network timeout test.
- Cleanup: removed `.py2apk/jasmin-baseline.json`; `sila clean --repo --dry-run` reports only standard Python caches (`.ruff_cache`, `__pycache__`).

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "writer-scans",
  "prime": {
    "ran": true,
    "timestamp": "2026-12-23T02:04:43+03:00"
  },
  "recall": [
    {"query": "mutable_lists", "matches": 5},
    {"query": "local_hints", "matches": 5},
    {"query": "non_final_locals", "matches": 5}
  ],
  "memos": [],
  "lessons": [
    {"id": "fact_9312b8a4"}
  ],
  "cases": [
    {"id": "fact_d9acb5b9"}
  ],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_ba0ca6a5e2f8"
  }
}
```
