# Facts: Allow an import inside a function

The `urlopen` sample imports `gzip` inside an `if` block in a function.

## Current Behavior

- `_ModuleMixin._collect_module_members` (`Py2APK/compiler_j/module.py:179`) calls `_ModuleMixin._record_import` (`Py2APK/compiler_j/module.py:325`) only for top-level `Import` and `ImportFrom` statements, and for imports inside `if TYPE_CHECKING` via `_ModuleMixin._collect_type_checking` (`Py2APK/compiler_j/module.py:162`).
- `_CompilerBase._statement` (`Py2APK/compiler_j/base.py:68`) dispatches statements through `STMT_HANDLERS`. `_ModuleMixin.STMT_HANDLERS` (`Py2APK/compiler_j/module.py:62`) does not register `ast.Import` or `ast.ImportFrom`, so any import inside a function or method body fails with `unsupported statement Import` or `unsupported statement ImportFrom`.
- `_ModuleMixin._compile_method` (`Py2APK/compiler_j/module.py:875`) returns early for `@contextmanager` functions and generators before normal statement lowering. Collecting function-body imports during `_collect_module_members` (before `_compile_module` and `_compile_class`) covers module functions, class methods, constructors, generators, and `@contextmanager` functions in one place.
- `_imported_modules` in `Py2APK/cli_compile.py:58` and `_imported_modules` in `Py2APK/cli_stubs.py:61` already use `ast.walk(tree)`. Module discovery, `_closure` (`Py2APK/cli_compile.py:81`), and stub generation already find modules imported only inside a function body.
- `_collect_imports` in `Py2APK/compiler_j/indexer.py:342` scans only module-level and `if TYPE_CHECKING` imports. Function-body imports are not used for module-level class bases, field types, or function signatures, so `indexer.py` does not need to change.

## Invariants

- `import` and `from ... import` inside a function or method body (including nested `if`, `for`, `while`, `try`, and `with` blocks) resolve through `_record_import` with the same rules as a module import.
- Aliases (`import mod as alias`, `from mod import fn as alias`) and multi-name imports (`from mod import a, b`) work through `_record_import` with no extra dispatch code.
- Compiling `ast.Import` or `ast.ImportFrom` as a statement emits no bytecode.
- The imported name is bound statically for the whole module, not lazily when the line or branch runs, and not scoped to one function. If two functions bind the same local alias to different targets, the later binding wins.
- Local variables and parameters shadow module-level imported constants and function refs because `_load_name` checks `self.locals` first.
- All existing rejection rules in `_record_import` and `_record_from_import` (`Py2APK/compiler_j/module.py:338`) stay intact: wildcard imports (`from mod import *`), unsupported relative imports (anything other than same-package `from .ClassName import ClassName`), unknown modules, and unknown imported members still fail at compile time.
- `Py2APK/stdlib/` is not modified by this goal.

## Git Pin Points
- goal first verification passed: `cdb3dcd`
- goal last verification passed: `cdb3dcd`
