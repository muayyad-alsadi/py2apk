# Facts: Lower module-level constants

`AF_INET: int = 2` is a static final field on the module class. Java
already has those. The compiler currently rejects module-level constant
assignments and does not index or resolve static fields on project
modules.

## Current state (verified)

- The module walk in `_ModuleMixin.emit`
  (`Py2APK/compiler_j/module.py`) keeps a function, a class, a pass,
  a constant expression, and an uninitialized builtin annotation.
  Every other statement raises `unsupported module statement`.
- Both `_index_source` (`Py2APK/compiler_j/indexer.py`) and
  `_ModuleMixin.emit` (`Py2APK/compiler_j/module.py`) only build a
  module class when `functions` is non-empty. A file with only
  constants fails, and a file with constants plus one class would
  take the single-class branch and drop the module class.
- `LocalType` (`Py2APK/compiler_j/types.py`) stores instance fields
  in `fields: dict[str, str]` (used by `_instance_field` for
  `getfield`). It has no `static_fields` map for module constants.
- `_dataclass_default_constant` (`Py2APK/compiler_j/types.py`)
  already validates `int`, `bool`, `float`, and `str` literals,
  including unary `-` on numeric literals, and rejects `bool` for
  `int`. `_CompilerBase._constant` (`Py2APK/compiler_j/base.py`)
  already emits Jasmin bytecode for `int`, `bool`, `float`, `str`,
  and `bytes`.
- `_CallsMixin._attribute` and `_CallsMixin._type_of_attribute`
  (`Py2APK/compiler_j/calls.py`) only check `self.catalog.field`
  (JAR catalog) for static fields, not `self.project`. Both emit and
  type-preview paths must resolve project static fields.
- `_bind_module_names` (`Py2APK/compiler_j/module.py`) publishes a
  static method or a class. It does not publish a static field.
- `_ModuleMixin._load_name` and `_ModuleMixin._type_of_name`
  (`Py2APK/compiler_j/module.py`) only check `self.locals` and
  function references. `_CompilerBase` (`Py2APK/compiler_j/base.py`)
  has no `imported_constants` map.
- `_ModuleMixin._store` (`Py2APK/compiler_j/module.py`) already
  rejects `mod.NAME = ...` (non-`self` attribute target), but
  silently creates a local variable for any `ast.Name` without
  checking bound constants.

## Invariants

- Accept module-level annotated assignments of literal `int`, `bool`,
  `float`, `str`, or `bytes` (including unary `-` on `int` and
  `float`; reject `bool` for `int`): e.g. `AF_INET: int = 2`,
  `ERR: int = -1`, `TIMEOUT: float = 1.5`, `CRLF: bytes = b"\r\n"`.
- Reject duplicate constant names in the same module.
- Emit `.field public static final` on the module class and
  initialize each constant in `<clinit>` via `putstatic`. No
  function call, name load, or operator other than unary `-` on a
  numeric literal is allowed in the initializer.
- Emit a module class whenever a file has functions or constants
  (including constants-only modules and modules with constants plus
  one or more classes). Keep `indexer.py` and `module.py` consistent
  on `class_package`.
- Reading `module.NAME`, `from module import NAME` (including `as`
  aliases), and `NAME` inside the defining module's functions or
  classes emits `getstatic` and types as the field descriptor in
  both emit and `_type_of_*` paths.
- Reassignment of a constant is rejected: `mod.NAME = ...`,
  module-scope reassignment or duplicate definition, and assigning
  to a bound constant name inside a function (unless shadowed by a
  parameter).
- Out of scope (deferred): unannotated `NAME = 2`, non-literal
  initializers, class-level static constants, and cross-module
  re-export of `from a import X` as `b.X` (each module defines its
  own constants).
- `byte-arrays` and this goal share `docs/covered.md` and
  `docs/not-covered.md`. Edit only the section this goal owns.
- `socket` depends on this goal for `AF_INET` and `SOCK_STREAM`.

## Git Pin Points
- goal claimed: `10adbb6`
- goal first verification passed: `c286215`
- goal last verification passed: `c286215`
