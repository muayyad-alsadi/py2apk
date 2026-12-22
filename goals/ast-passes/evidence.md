# Evidence: Two AST passes, with processors that anyone can add

Verdict: PASS

## Implementation Summary

- Added the two-pass AST lowering framework in
  `Py2APK/compiler_j/passes/__init__.py` (`Ctx`, `register_processor`,
  `processor_names`, `processor_off`, `run_pass2`, and `lower`) and wired
  `compile_py2j` (`Py2APK/compiler_j/compiler.py`) to call `lower`.
- Migrated all `_PythonCalls` / `rewrite_calls` rewrites to
  `Py2APK/compiler_j/passes/calls.py`, added `dict(gen)` and
  `xs.extend(gen)`, and removed `rewrite_calls` and `_PythonCalls` from
  `Py2APK/compiler_j/comprehensions.py`.
- Moved six writer rewrites into `Py2APK/compiler_j/passes/statements.py`
  (`match`, `del d[k]`, `assert`, `a[i] += v` / `a.b.c += v`,
  `print(*items)`, and `divmod(a, b)`) and removed the replaced lowering
  from `builtins.py`, `containers.py`, `module.py`, and `places.py`.
- Added five new Python forms:
  - `chained_in` (`1 < x in items`, `not in`, length 3+ chains with
    inline `:=` binding for non-`Name`/`Constant` middle operands) in
    `Py2APK/compiler_j/passes/sugar.py`.
  - Generalized `spread_print` (`print(0, *items, 9)`, `print(*a, *b)`,
    mixed types with `sep=` and `end=`) in
    `Py2APK/compiler_j/passes/statements.py`.
  - `map_multi` (`map(f, a, b, ...)` for `N >= 2` sequences, including
    `lambda` parameter inlining) in `Py2APK/compiler_j/passes/sugar.py`.
  - `filter_none` (`filter(None, items)`) in
    `Py2APK/compiler_j/passes/sugar.py`.
  - `from math import pi, e, tau` (with `as` aliases and local/parameter
    shadowing) in `_bind_math_from_import`, `_load_name`, and
    `_type_of_name` in `Py2APK/compiler_j/module.py`.
- Added `just jasmin-snapshot` and `just jasmin-diff` in `justfile`.
- Added `tests/idioms/ast_sugar.py` and `tests/test_ast_passes.py`, and
  updated `tests/test_pythonic_types.py` and
  `tests/test_cli_compile_lambda.py`.
- Documented the two-pass architecture and eleven rules in
  `docs/ast-passes.md`, linked it from `docs/README.md`, updated
  `docs/covered.md`, `docs/not-covered.md`, and `AGENTS.md`.

## Jasmin Diff Verification

Baseline captured before code changes (`just jasmin-snapshot`: 182
normalized `.j` files across all existing `tests/idioms` and templates).

- After Phase 2 (`rewrite_calls` -> `passes/calls.py`): `0` diffs across
  all 182 files.
- After moving `match`, `del d[k]`, and `print(*items)`: `0` diffs across
  all 182 files.
- After moving `assert`, `a[i] += v` / `a.b.c += v`, and `divmod(a, b)`:
  3 allowlisted diffs (179 files byte-for-byte identical):
  - `idioms/local_inner_ops/app.j`: `assert` now lowers through
    `if not x: raise AssertionError()` instead of custom bytecode;
    runtime output is identical (verified by
    `test_assert_messages_match_cpython` for no-msg, `str`, `int`, `bool`,
    `None`, and `list`).
  - `idioms/item_methods/app.j`: `g["b"] += 1` uses 2 fewer local slots
    (no temporary locals for plain `Name`/`Constant` receiver and index).
  - `idioms/negative_index/app.j`: `a[i] += 5` uses 2 fewer local slots
    (no temporary locals for plain `Name` receiver and index).

## Performance (kitchensink template, 10 files)

| Metric | Baseline (`rewrite_calls`) | After (`run_pass2`) | Target |
|---|---|---|---|
| Median (10 runs) | 15.568 ms | 30.257 ms | < 50 ms |

## Validation Results

- `just check`: PASS (`ty check --error-on-warning Py2APK tests`).
- `just lint`: PASS (`ruff check .`).
- `ripwire . --doc-drift --legend=compact`: PASS (`docs="73" clean="73" drift="0"`).
- `python3 -m unittest discover -s tests -p "test_ast_passes.py" -v`: 10/10 PASS.
- `python3 -m unittest discover -s tests -p "test_pythonic_types.py" -v`: 2/2 PASS (all 70 idioms including `tests/idioms/ast_sugar.py` match CPython on JVM).
- `python3 -m unittest discover -s tests -p "test_cli_compile_lambda.py" -v`: 19/19 PASS.
- Full test suite (`python3 -m unittest discover -s tests -v`): 363/371 PASS; the 8 failures are pre-existing `ty` `unused-awaitable` -> `unused-coroutine` renamed-rule warnings in untouched `templates/*/pyproject.toml`.
- `ripwire . --quality-delta --legend=compact`: 0 new coupling cycles (`coupling_deferred_edges="3"`), 0 gating duplication rows. Remaining 4 preexisting-worse gating rows are table-dispatched/mixin false-positive dead-code (`_text_value` via `EXPR_HANDLERS`, `_container_call` via mixin) and pre-existing `short-horizon-churn` on `module.py`.

## Memory Writes

```sila/memory-writes/v1
prime:
  timestamp: "2026-12-22T13:25:00+03:00"
recalls:
  - query: "NodeTransformer"
    matches: 0
  - query: "rewrite_calls"
    matches: 5
  - query: "AST pass"
    matches: 5
writes:
  - kind: "case"
    id: "fact_145aebee"
    files:
      - "Py2APK/compiler_j/passes/__init__.py"
      - "Py2APK/compiler_j/passes/calls.py"
      - "Py2APK/compiler_j/passes/statements.py"
      - "Py2APK/compiler_j/passes/sugar.py"
facts_verify:
  exit_code: 0
  violation_delta: 0
handoff:
  id: "hoff_d11bd3a0a776"
```
