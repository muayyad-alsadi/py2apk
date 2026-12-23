# Evidence: Functions in functions, nonlocal, global, and generator values

Verdict: PASS

## Implementation Summary

Delivered in three reversible commits plus final docs/verification commit:

1. **Generator values and `enumerate()` (`ec3a1fd`)**
   - Extended `_local_types` and `_Reader` in `Py2APK/compiler_j/infer.py` for `for`/`with`/`except`/tuple unpacking, subscripts, comprehensions, `max`/`min`/`sorted`/`list`/`set`/`sum`/`d.get()`, `NamedExpr`, and `self` from enclosing `ClassDef`, and exposed `build_known`, `local_types_of`, `expr_type_of`, `iter_elem_type_of`, and `infer_function_return`.
   - Extended `Ctx` in `Py2APK/compiler_j/passes/__init__.py` with `add_top_level`, `ensure_import`, `enclosing_class`, `func_stack`, `parents`, and `box_classes`; `_flush_added` appends queued items after the walk and runs `collect_function_facts` on every added top-level function and class method.
   - Added `genexpr_value` and `enumerate_value` in `Py2APK/compiler_j/passes/closures.py`, preserving all fused consumers (`dict`, `sorted`, `join`, `list`, `tuple`, `set`, `reversed`, `extend`, `sum`, `any`, `all`, `min`, `max`, `asyncio.gather(*genexpr)`, `For.iter`, and `comprehension.iter`).
   - Added `tests/idioms/closures_genexpr.py`.

2. **Nested functions, single-field box classes, and `nonlocal` (`07fcaac`)**
   - Added `closures_nested` in `Py2APK/compiler_j/passes/closures.py` registered before `function_facts`.
   - Hoists nested `def`, `async def`, and nested generators to top-level `$` functions via `ctx.new_name`, with fixed-point capture propagation (self-recursive, sibling-calling, 3-level nested), return-type inference for unannotated inner defs, `self` renaming when hoisting from a method, plain function name when uncapturing, and `Callable` annotation + `lambda` when capturing.
   - Boxes `nonlocal`, reassigned, loop-var, late-bound (assigned after `def`), and mutated-list captures in generated per-type single-field `$Box` classes (using `$grown[T]` for mutable lists), allocated once at defining-function entry; rewrites `AugAssign` directly and routes non-attribute targets (`for`, tuple, `with`, `except`, `del`) through `$held` temporaries.
   - Updated mutually exclusive branch (`If`/`Try`) assignment counting in `Py2APK/compiler_j/passes/facts.py` and `closures.py` so `weather_builtin` has zero unintended Jasmin diffs.
   - Added `tests/idioms/closures_nested.py` and updated obsolete refusal tests.

3. **Module-level `global` (`9b2f521`)**
   - Collected `global` names in Pass 1 (`infer_types` -> `get_global_names`) into `Ctx`.
   - Added `global_decl` and `global_refs` in `Py2APK/compiler_j/passes/closures.py` lowering `int`, `str`, and `float` module globals to 1-item module lists across all readers and writers (including earlier functions without a `global` statement), respecting local/parameter shadowing, and rejecting unsupported module global types and cross-module mutable globals with clear hints.
   - Added `tests/idioms/closures_global.py` and error/hint tests in `tests/test_ast_passes.py`.

4. **Documentation & regression updates**
   - Updated `docs/ast-passes.md`, `docs/covered.md`, `docs/not-covered.md` (including the `ArrayList`-to-array parameter copy behavior under "Results that differ from CPython"), and `ROADMAP.md`.

## Baseline & Impact Checks

- `sila prime`: ran at `2026-12-23T12:51Z`.
- `sila recall` queries: `closure` (5 matches), `nonlocal` (5 matches), `captured local` (5 matches), `generator expression` (5 matches).
- `ripwire . --impact=` checked for `_local_types`, `infer_types`, `run_pass2`, and `collect_function_facts`.
- `just jasmin-snapshot` saved 223 baseline Jasmin files; `just jasmin-diff` reported `0` unexpected diffs across all 223 files after Phases 1, 2, 3, and 4.

## Validation Results

- `just check`: PASS (`ty check --error-on-warning Py2APK tests`).
- `just lint`: PASS (`ruff check .`).
- `ripwire . --doc-drift --legend=compact`: `0` drift in all touched docs (`docs/ast-passes.md`, `docs/covered.md`, `docs/not-covered.md`, `ROADMAP.md`).
- `ripwire . --quality-delta --legend=compact`: PASS (`regressions="0" minor="0" gating="0" verdict="pass"`).
- `tests/idioms/closures_genexpr.py`, `tests/idioms/closures_nested.py`, `tests/idioms/closures_global.py`: all match CPython byte-for-byte on the JVM.
- `test_ast_passes` (AST validation, Rule 11 no shared nodes, pass-2 idempotence on all idioms/templates, and all 9 closure/genexpr/global error cases): PASS.
- Full test suite (`python3 -m unittest discover -s tests -v`): 383/391 PASS; the 8 failures are pre-existing `ty` `unused-awaitable` -> `unused-coroutine` renamed-rule warnings in untouched `templates/*/pyproject.toml` (matching `goals/ast-passes/evidence.md`).
- Cleanup: removed `.py2apk/jasmin-baseline.json`; `sila clean --repo --dry-run` reports nothing attributable to this goal.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "closures",
  "prime": {
    "ran": true,
    "timestamp": "2026-12-23T12:51:06Z"
  },
  "recall": [
    {"query": "closure", "matches": 5},
    {"query": "nonlocal", "matches": 5},
    {"query": "captured local", "matches": 5},
    {"query": "generator expression", "matches": 5}
  ],
  "memos": [],
  "lessons": [
    {"id": "fact_bc540bd6"}
  ],
  "cases": [
    {"id": "fact_54630766"}
  ],
  "facts_verify": {
    "exit_code": 0,
    "violation_delta": 0
  },
  "handoff": {
    "id": "hoff_d75a195934e0"
  }
}
```
