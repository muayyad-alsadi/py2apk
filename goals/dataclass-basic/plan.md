# Plan: Lower a basic dataclass

Design is fixed in [`facts.md`](facts.md). Type every new function.
Return early from a failing guard. Edit only this goal's section of
the shared docs.

## Phase 1 — Skip host `dataclasses` and recognize the decorator

- [x] In `Py2APK/cli_compile.py` (`_imported_modules`), skip `dataclasses`
      alongside `typing` and `collections.abc` for both `import` and
      `from ... import` so `_closure` never pulls host `dataclasses.py`.
- [x] In `Py2APK/compiler_j/module.py` (`_record_import`,
      `_record_from_import`) and `Py2APK/compiler_j/indexer.py`
      (`_collect_imports`), recognize `import dataclasses` (with alias)
      and `from dataclasses import dataclass` (with alias). Reject
      unsupported names from `dataclasses` (such as `field`).
- [x] In `_compile_class`, allow one `@dataclass`, `@dataclass()`,
      `@dataclasses.dataclass`, or `@dataclasses.dataclass()` decorator
      with no args or keywords. Reject base classes, explicit `__init__`,
      other decorators, or decorator arguments.

## Phase 2 — Fields, defaults, and `LocalType` metadata

- [x] Add `constructor_defaults: dict[str, ast.expr]` (or typed literal
      defaults) to `LocalType` in `Py2APK/compiler_j/types.py`.
- [x] Update `Py2APK/compiler_j/indexer.py` (`_index_class`) to index
      `@dataclass` fields (including trailing literal defaults, unary
      `-` on `int`/`float`, strict `bool` vs `int` checks) and populate
      `fields`, `constructor`, `constructor_names`, and
      `constructor_defaults` for both same-file and cross-file callers
      (and for `json-values`).
- [x] Update `Py2APK/compiler_j/module.py` (`_compile_class`) to validate
      fields (types in `str`/`int`/`float`/`bool`, no duplicates, no
      required field after a defaulted field, strict literal type match)
      and emit `<init>` assigning each parameter to its field. Keep user
      methods intact.

## Phase 3 — Constructor calls with omitted defaults

- [x] Update `Py2APK/compiler_j/calls.py` (`_emit_constructor` and
      argument ordering) to fill omitted constructor arguments from
      `LocalType.constructor_defaults` for both positional calls
      (`InventoryItem("widget", 3.0)`) and keyword calls
      (`InventoryItem(name="widget", unit_price=3.0)`), while still
      rejecting missing required arguments, unknown keywords, and
      duplicate arguments.

## Phase 4 — Proof and docs

- [x] Add table-driven tests in `tests/test_cli_compile_stdlib.py`:
      - `InventoryItem` with `total_cost`, multiple trailing defaults,
        negative default, `@dataclasses.dataclass`, `@dataclass()`,
        positional and keyword default omission, and cross-file import.
      - Rejection cases: required field after default, explicit `__init__`,
        base class, `@dataclass(frozen=True)`, `field()`, `bool`/`int`
        default mismatch, non-literal default, unsupported field type.
      - Assemble and run on the JVM with `jasmin.jar` when available to
        verify no `VerifyError` and exact runtime return values.
- [x] Run `python3 -m unittest tests.test_cli_compile_stdlib -v`,
      `just check`, and `just lint`.
- [x] Document the slice in `docs/covered.md` and update
      `docs/not-covered.md` (keeping `field()`, `frozen`, `order`,
      inheritance, and `__eq__`/`__repr__` rejected).
- [x] Write `goals/dataclass-basic/evidence.md` with a standalone
      `Verdict: PASS` line.
