# Facts: Eliminate dependency cycles in compiler passes and test helpers

Source: `docs/diagram.md` Part 2 (Card 1) and `ripwire . --report` cycle
analysis, verified at commit `0ac31a1`.

## Current State (Verified)

1. **8-file `TYPE_CHECKING` cycle (`Py2APK/compiler_j/passes/`)**:
   - `passes/__init__.py` defines `Ctx`, `Processor`, `_PROCESSORS`,
     `_DISABLED`, `_PROCESSOR_NAMES`, `_module_has_import`, `Predicate`,
     `Transform`, `register_processor`, `processor_names`, and
     `processor_off`, then imports 7 sibling pass modules (`await_suspend.py`,
     `calls.py`, `closures.py`, `facts.py`, `statements.py`, `sugar.py`,
     `text_formats.py`) with `# noqa: E402` at the bottom of the file.
   - All 7 pass modules import `Ctx` back from `Py2APK.compiler_j.passes`
     inside `if TYPE_CHECKING:`.
2. **Hidden runtime cycle (`types.py` -> `passes.call_forms` -> `passes/__init__.py` -> `infer.py` -> `types.py`)**:
   - Hidden behind function-local imports in `Py2APK/compiler_j/types.py`, so
     `ripwire` does not report it. `passes/call_forms.py` imports nothing
     from `Py2APK.compiler_j`, so moving it to `Py2APK/compiler_j/call_forms.py`
     eliminates the runtime cycle completely.
3. **2-file test cycle + duplicated tool lookups (`tests/`)**:
   - `_find_jvm_tools` (`tests/test_print_call_and_bytes_text.py:267`) is
     lazily imported by `tests/_compile_helpers.py` (`_run_jvm_case`), and
     imported by 11 other test files (`test_async_await.py`,
     `test_async_runtime.py`, `test_cli_compile_arithmetic.py`,
     `test_cli_compile_fstring.py`, `test_cli_compile_generator.py`,
     `test_cli_compile_stdlib.py`, `test_function_defaults.py`,
     `test_python_idioms.py`, `test_pythonic_types.py`, `test_super_init.py`,
     `test_urlopen.py`).
   - 5 additional duplicated tool lookups exist in `test_gzip_decompress.py`,
     `test_byte_slice.py`, `test_cli_compile_fstring.py`, and two in
     `test_cli_compile_stdlib.py`.
4. **Nondeterminism & test drift on HEAD `0ac31a1` (must stabilize in Phase 0)**:
   - `_select_boxed_vars` (`Py2APK/compiler_j/passes/closures.py:1408`)
     iterates over a set of `(_Scope, str)` where `_Scope` hashes by memory
     address, making `just jasmin-diff` fail on an unchanged tree.
   - `sequence_ordering` fails intermittently (5/64 runs) due to `id()` reuse
     on freed AST nodes keyed in `wanted_items`
     (`Py2APK/compiler_j/containers.py`).
   - `tests/test_function_defaults.py` (`async_function_default`) fails on
     HEAD expecting `fetch(II)` while the compiler emits `fetch$plain(II)`.

## Architectural Invariants & Constraints

- Keep the public `Py2APK.compiler_j.passes` API unchanged (`lower`,
  `run_pass2`, `processor_names`, `processor_off`, `Ctx`, `Processor`,
  `register_processor`), re-exported via `__all__` in `passes/__init__.py`
  (avoids Ruff `F401`).
- Keep processor registration order in `_PROCESSORS` (`processor_names()`)
  identical.
- Move the 7 pass imports to the top of `passes/__init__.py` and delete all
  `# noqa: E402` comments.
- Move `import shutil` from `tests/test_print_call_and_bytes_text.py` into
  `tests/_compile_helpers.py` alongside `_find_jvm_tools`, update all 11
  caller test files directly (no re-export shim), and replace the 5 copied
  tool lookups.
- Add `tests/test_import_cycles.py` (stdlib only) checking top-level, lazy,
  `TYPE_CHECKING`, and package `__init__` edges.
- Zero Jasmin diffs (`PYTHONHASHSEED=0 just jasmin-diff`) across Phases 1–3.

## Git Pin Points
- goal created: `ee0452b`
- goal claimed: `c972b88`
- goal first verification passed: `409288d`
- goal last verification passed: `409288d`
