# Evidence: Close small syntax, global, lambda, slice, and format chores

Verdict: PASS

## Implementation Summary

- **Item 1 (`from asyncio import` and aliased `asyncio`)**: Added
  pre-Pass-1 `_normalize_asyncio_imports` in
  `Py2APK/compiler_j/call_forms.py` (called by both `indexer._read_tree`
  and `passes.lower`) to canonicalize unshadowed
  `from asyncio import to_thread, create_task, run, ensure_future, gather`
  (including `as` aliases) and `import asyncio as aio` to
  `asyncio.<name>`, inserting `import asyncio` when needed, and updated
  `_bind_module_names` in `Py2APK/compiler_j/module.py` to allow those
  compiler-only names.
- **Item 2 (wider mutable module `global` types)**: Split
  `prepare_globals` in `Py2APK/compiler_j/passes/closures.py` (complexity
  reduced from 28 to 1). Kept 1-item lists for `int`, `str`, `float`,
  `bool`, `long`, `double`, `bytes`, and `object` (zero Jasmin churn on
  shipped idioms). Extended `_get_or_create_box_class(..., with_init=True)`
  and `_module_constant` / `_prebind_local_classes` in `module.py` plus
  `_value_field` / `_property` in `calls.py` so class objects,
  annotated `T | None` (including `= None`), `list[T]`, `dict[K, V]`,
  and `set[T]` module globals work via `$GBox` statics.
- **Item 3 (`lambda` and nested `def` default arguments)**: Added
  creation-time value capture in `_bind_lambda_defaults` and
  `_infer_lambda_result` in `Py2APK/compiler_j/lambdas.py` (covering
  `Callable`, Java listeners, `key=`, `map`, loop capture
  `[lambda i=i: i for i in range(3)]`, and keyword-only defaults),
  added immediate lambda call support in `calls.py`, added
  `local_defaulted_lambda` in `passes/closures.py` for local multi-arity
  `f = lambda x, y=1: ...`, and enabled nested `def` defaults used as
  values in `_def_as_value`.
- **Item 4 (`dict |= pairs`)**: Added `class_fields` attribute inference
  in `Py2APK/compiler_j/infer.py`, allowed 2-tuple genexprs under
  `AugAssign(BitOr)` in `_is_fused_genexpr`, and registered
  `dict_ior_pairs` in `passes/calls.py` reusing `_as_dict` so
  `_dict_augmented_assign` keeps in-place `putAll` semantics for lists,
  `zip`, `.items()`, generators, and attribute targets (`c.d |= pairs`).
- **Item 5 (stepped slice assign, stepped `del`, and eval order)**:
  Added `list_slice_assign_step` and `list_slice_delete_step` in
  `Py2APK/stdlib/py2apk.py` (and ran `touch Py2APK/stdlib`), updated
  `_slice_store` (complexity reduced from 23 to 10) to evaluate RHS
  before target/bounds and dispatch stepped stores, added `_slice_delete`
  in `collections.py` + `containers.py`, and updated `lower_del_subscript`
  in `passes/statements.py`.
- **Item 6 (inline `slice(...)` and `sugar.py` shadowing)**: Added
  pre-Pass-1 `_normalize_inline_slices` in `call_forms.py` rewriting
  unshadowed 1/2/3-arg `xs[slice(...)]` to `ast.Slice` (mapping literal
  `None` to omitted bounds and leaving 0/>3/keyword/starred forms
  rejected), and added `is_builtin_call` checks to `is_map_multi` and
  `is_filter_none` in `passes/sugar.py`.
- **Item 7 (`%.*d`, known-arity tuple `%`, `"%s" % t` fix, stale docs)**:
  Lowered integer `%.*d` / `%*.3d` via `py2apk.fmt_int` in
  `passes/text_formats.py`, routed all known-arity tuple variables
  (including `"%d %d" % t` and `"%s" % t`) through `lower_percent_format`
  with single RHS evaluation and arity checking, kept `"%b"` rejected
  (matching CPython), added regression idioms for already-shipped `z`,
  `n`, and negative `%0*d`, and updated `docs/ast-passes.md`,
  `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`.

## Validation Results

- `just check`: PASS (`ty check --error-on-warning Py2APK tests`, 0 diagnostics).
- `just lint`: PASS (`ruff check .`, 0 errors).
- `PYTHONHASHSEED=0 just jasmin-diff`: 620/622 files unchanged; 2 expected
  diffs (`idioms/list_fill/app.j`, `idioms/typed_slices/app.j`) from the
  CPython RHS-first `_slice_store` evaluation-order fix; removed
  `.py2apk/jasmin-baseline.json`.
- `tests/idioms/pass2_syntax_chores.py`: 40/40 lines match CPython
  byte-for-byte on the JVM.
- Targeted `just test` (9/9 suites PASS): `tests/test_ast_passes.py`,
  `tests/test_cli_compile_fstring.py`,
  `tests/test_cli_compile_collections.py`,
  `tests/test_cli_compile_lambda.py`, `tests/test_function_defaults.py`,
  `tests/test_async_await.py`, `tests/test_writer_scans.py`,
  `tests/test_pythonic_types.py`, and `tests/test_python_idioms.py`.
- `ripwire . --quality-delta --format=lines`: 0 complexity regressions
  (`prepare_globals` 28 -> 1, `_slice_store` 23 -> 10, `_pct_spec_parts`
  24 -> 21), 0 production-code duplications, 0 verbosity regressions.
- `ripwire . --doc-drift --legend=dict`: 0 new drift in updated docs.
- `sila clean --repo --dry-run`: only standard Python caches; no
  goal-specific build artifacts left behind.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "pass2-syntax-chores",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "pass2 lowering normalize_signatures", "matches": 5},
    {"query": "mutable module global box class", "matches": 5},
    {"query": "lambda default arguments capture", "matches": 5},
    {"query": "stepped slice assignment", "matches": 5},
    {"query": "percent format tuple precision", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [
    {"id": "fact_5684da3b"}
  ],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_5a5e0fb624a1"
  }
}
```
