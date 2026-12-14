# Plan: Lower module-level constants

Design is fixed in [`facts.md`](facts.md). Execute in order. Type
every new function. Return early from a failing guard.

## Phase 1 — Index and validate constants

- [x] Add `static_fields: dict[str, str] = field(default_factory=dict)`
      to `LocalType` in `Py2APK/compiler_j/types.py`.
- [x] Share a literal-constant helper in `Py2APK/compiler_j/types.py`
      (reusing `_dataclass_default_constant` logic and adding `bytes`)
      that accepts `int`, `bool`, `float`, `str`, and `bytes`
      (including unary `-` on `int`/`float`, rejecting `bool` for
      `int`).
- [x] In `Py2APK/compiler_j/indexer.py`, index module-level annotated
      constants into `LocalType.static_fields` and reject duplicate
      names. Create the module `LocalType` whenever
      `functions or constants` is non-empty, and use the same
      condition for `class_package` when classes share the file.
- [x] Add `self.imported_constants: dict[str, tuple[str, str, str]]`
      to `_CompilerBase` in `Py2APK/compiler_j/base.py`.

## Phase 2 — Emit fields and `<clinit>`

- [x] In `_ModuleMixin.emit` (`Py2APK/compiler_j/module.py`), accept
      module-level annotated assignments of `int`, `bool`, `float`,
      `str`, and `bytes` literals. Reject any other value or
      annotation with `unsupported module statement`, and reject
      duplicate constant names.
- [x] Trigger module-class emission when `functions or constants` is
      non-empty (so constants-only modules and constants + class
      modules compile cleanly).
- [x] Emit `.field public static final <name> <desc>` on the module
      class and emit `.method static <clinit>()V` that loads each
      literal via `self._constant(...)` and `putstatic`s it
      (`.limit stack 4` when a `bytes` constant is present, else `1`;
      `.limit locals 0`; `return`).
- [x] Seed `self.imported_constants` with the defining module's own
      constants so functions and classes in the same file can read
      `NAME` directly.

## Phase 3 — Read constants and reject reassignment

- [x] In `Py2APK/compiler_j/calls.py`, update both `_attribute` and
      `_type_of_attribute` to resolve `owner` in `self.project`
      (`static_fields`) before falling back to `self.catalog.field`.
      Emit `getstatic <owner>/<name> <desc>` and return `<desc>`.
- [x] In `Py2APK/compiler_j/module.py`, update `_bind_module_names`
      to bind `from module import NAME` (including `as` aliases) into
      `self.imported_constants` when `NAME` is in
      `found.static_fields`.
- [x] In `Py2APK/compiler_j/module.py`, update both `_load_name` and
      `_type_of_name` to resolve `self.imported_constants` (when not
      shadowed by a local or parameter), emitting `getstatic`.
- [x] In `Py2APK/compiler_j/module.py`, reject reassignment in `_store`
      when assigning to a bound constant name not shadowed by a
      parameter (keeping `mod.NAME = ...` rejected as well).

## Phase 4 — Proof and docs

- [x] Extend `tests/test_cli_compile_stdlib.py` with table-driven
      tests covering:
      - constants-only module, constants + functions, and constants +
        class;
      - `int`, negative `int`, `bool`, `float`, negative `float`,
        `str`, and `bytes`;
      - same-module read (`NAME`), attribute read (`mod.NAME`),
        `from mod import NAME`, `from mod import NAME as ALIAS`, and
        `_type_of_*` contexts (arithmetic, f-strings, comparisons);
      - emitted `.field public static final`, `<clinit>`, `putstatic`,
        and `getstatic`;
      - rejection paths: non-literal initializer, `bool` for `int`,
        duplicate constant name, unannotated `NAME = 2`,
        `mod.NAME = ...`, and reassigning a constant inside a
        function.
- [x] Run `python3 -m unittest tests.test_cli_compile_stdlib -v`,
      then `just check` and `just lint`.
- [x] Document the five constant kinds and read forms in
      `docs/covered.md`. In `docs/not-covered.md`, note that
      non-literal initializers, unannotated module assignments, and
      cross-module constant re-exports stay rejected.
- [x] Complete the memory protocol (`sila prime`, `sila recall`,
      memory write, `sila facts verify`, `sila handoff`) and write
      `goals/module-constants/evidence.md` with a standalone
      `Verdict: PASS` line.
