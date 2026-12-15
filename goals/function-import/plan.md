# Plan: Allow an import inside a function

Design is fixed in [`facts.md`](facts.md).

## Phase 1 — Collect and ignore

- [x] Claim the goal lock, run `sila prime`, and run `sila recall "import"` before editing code.
- [x] In `Py2APK/compiler_j/module.py`, add a helper on `_ModuleMixin` that walks `ast.Import` and `ast.ImportFrom` statements inside the bodies of collected module functions and class methods (including nested `if`, `for`, `while`, `try`, and `with` blocks), and calls `_record_import` for each one during `_collect_module_members`.
- [x] In `Py2APK/compiler_j/module.py`, register `ast.Import` and `ast.ImportFrom` in `_ModuleMixin.STMT_HANDLERS` pointing to a no-op handler so statement compilation emits no bytecode.

## Phase 2 — Table-driven tests

- [x] Add table-driven acceptance tests in `tests/test_function_import.py` covering:
  - `import time` inside an `if` branch in a module function calling `time.sleep(1)` (verifying end-to-end `compile_project` closure discovery when `time` is imported only inside the function).
  - `from ... import ...`, `as` aliases, and multi-name imports inside a function body (e.g., `import math as m`, `from math import sqrt as root, floor`).
  - An import inside a class method, constructor, generator, `@contextmanager`, and nested `try`, `with`, `for`, and `while` blocks.
- [x] Add table-driven rejection tests in `tests/test_function_import.py` verifying that inside a function body:
  - wildcard import (`from time import *`) fails;
  - unsupported relative import (`from . import helper` and `from ..pkg import fn`) fails;
  - unknown module (`import no_such_module_xyz`) fails;
  - unknown member (`from time import no_such_fn`) fails.

## Phase 3 — Docs, verification, and closeout

- [ ] Update `docs/covered.md` to document `import` and `from ... import` inside functions and methods (including nested blocks).
- [ ] Update `docs/not-covered.md` to note that function-body imports are static and module-wide (not lazy on branch execution and not function-scoped).
- [ ] Run `ripwire . --doc-drift --legend=compact` and confirm `drift="0"` on touched docs.
- [ ] Run targeted tests (`python3 -m unittest tests.test_cli_compile_stdlib -v`), `just check`, `just lint`, and the full test suite (`python3 -m unittest discover -s tests -v`).
- [ ] Record at least one grounded Sila memory entry (`case` or `lesson`), run `sila facts verify`, and write `goals/function-import/evidence.md` with `## Memory Writes` (`sila/memory-writes/v1`) and a standalone `Verdict: PASS` line.
- [ ] Commit with `[goal: function-import]`, certify via `sila goals certify function-import --evidence=goals/function-import/evidence.md`, run `sila goals`, verify `sila goals --json` (`status: "implemented"`, `verification_status: "verified"`, `unverified_count: 0`), and run `sila handoff`.
