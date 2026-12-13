# Facts: Lower a basic dataclass

`dataclasses.py` is pure Python. It is not the file to compile.
CPython `dataclasses.py` imports `sys`, `types`, `keyword`,
`itertools`, `abc`, `reprlib`, and lazily `copy` and `re`. The
decorator builds methods at runtime. This compiler emits the class
once, so the basic form is a compile-time lowering.

## Current state (verified)

- `Py2APK/cli_compile.py` (`_imported_modules`) skips `typing`,
  `collections.abc`, and `__future__`, but does not skip `dataclasses`.
  Without skipping it there, `_closure` calls `resolve_module` and
  pulls host `dataclasses.py` into the build before lowering runs.
- `Py2APK/compiler_j/module.py` (`_compile_class`) rejects any class
  decorator (`class decorators and class keywords are unsupported`)
  and rejects any field with an initializer
  (`fields must be uninitialized annotated names`).
- `Py2APK/compiler_j/types.py` (`LocalType`) stores `constructor`,
  `fields`, and `constructor_names`, but has no field/constructor
  default values.
- `Py2APK/compiler_j/indexer.py` (`_index_class`) skips `AnnAssign`
  when `item.value is not None`, and only populates `constructor` and
  `constructor_names` when an explicit `def __init__` is present.
- `Py2APK/compiler_j/calls.py` (`_emit_constructor`, `_order_arguments`,
  `_emit_arguments`) requires every constructor parameter to be passed
  explicitly and cannot fill omitted defaults.
- `docs/not-covered.md` shows `@dataclasses.dataclass` as rejected.

## Invariants

- Accept `from dataclasses import dataclass` (with optional `as` alias)
  and `import dataclasses` (with optional `as` alias) without invoking
  `resolve_module` or compiling host `dataclasses.py`.
- Accept a single `@dataclass`, `@dataclass()`, `@dataclasses.dataclass`,
  or `@dataclasses.dataclass()` decorator with no arguments or keywords.
  Reject any other class decorator, decorator arguments, or multiple
  decorators.
- Fields are annotated `str`, `int`, `float`, or `bool`. Reject
  duplicate field names, unannotated assignments, and unsupported field
  types.
- Support zero or more trailing literal defaults (`str`, `int`, `float`,
  `bool`, including unary `-` on `int` and `float`). Check `bool`
  strictly separate from `int` (`type(v) is bool` vs `type(v) is int`).
  Reject a non-default field after a field with a default, and reject
  non-literal defaults.
- Synthesize `<init>` assigning all fields in declaration order. Reject
  an explicit `__init__`, base classes, or class keywords on a
  `@dataclass`. Keep normal user methods such as `total_cost`.
- Record field descriptors, constructor parameter types/names, and
  default values on `LocalType` in `indexer.py` so both cross-file
  constructor calls (positional or keyword, with trailing defaults
  omitted) and `json-values` can use them.
- Out of scope: `field()`, `frozen`, `order`, `__eq__`/`__repr__`
  synthesis, `__post_init__`, inheritance, `ClassVar`, `InitVar`,
  mutable defaults, and nested dataclasses.

## Git Pin Points
- goal claimed: `2583ca4`
- goal first verification passed: `58180dc`
- goal last verification passed: `58180dc`
