# Plan: Eliminate dependency cycles in compiler passes and test helpers

Read [facts.md](facts.md) first.

## Phase 0 — Stabilize HEAD and baseline

- [x] Claim the goal lock (`sila goals claim refactor-zero-cycles`), run
      `sila prime` and `sila recall "passes registry cycle"`. Record results
      for `evidence.md`.
- [x] Fix `_select_boxed_vars` (`Py2APK/compiler_j/passes/closures.py:1408`)
      to iterate `sorted(var_caps[s], key=lambda c: (c[0].depth, c[1]))`, and
      add a multi-process determinism test in `tests/test_ast_passes.py`.
- [x] Fix `wanted_items` `id()` reuse in `Py2APK/compiler_j/containers.py`
      (keep AST node keys alive) and add a regression test for
      `sequence_ordering`.
- [x] Verify `fetch$plain(II)` is intended for `async_function_default` and
      fix `tests/test_function_defaults.py`.
- [x] Record `processor_names()` and run `PYTHONHASHSEED=0 just jasmin-snapshot`,
      then confirm `PYTHONHASHSEED=0 just jasmin-diff` reports 0 diffs across
      repeated runs. Commit Phase 0 under `fix:`.

## Phase 1 — Break the 8-file cycle in `Py2APK/compiler_j/passes/` (Card 1)

- [x] Run `ripwire . --impact=Py2APK/compiler_j/passes/__init__.py:Ctx --format=lines --limit=20`
      and `--impact=Py2APK/compiler_j/passes/__init__.py:register_processor --format=lines --limit=20`.
- [x] Create leaf module `Py2APK/compiler_j/passes/registry.py` containing
      `Ctx`, `Processor`, `_PROCESSORS`, `_DISABLED`, `_PROCESSOR_NAMES`,
      `_module_has_import`, `Predicate`, `Transform`, `register_processor`,
      `processor_names`, and `processor_off`.
- [x] Update `Py2APK/compiler_j/passes/__init__.py`: import and re-export the
      public API via `__all__`, move the 7 sibling pass imports to the top,
      and delete all 7 `# noqa: E402` comments.
- [x] Update all 7 pass modules (`await_suspend.py`, `calls.py`,
      `closures.py`, `facts.py`, `statements.py`, `sugar.py`,
      `text_formats.py`) to import `Ctx` under `TYPE_CHECKING` from
      `Py2APK.compiler_j.passes.registry`.
- [x] Add a test in `tests/test_ast_passes.py` verifying
      `passes.Ctx is registry.Ctx`,
      `passes.register_processor is registry.register_processor`, and that
      `passes/registry.py` imports no sibling pass module.

## Phase 2 — Break the hidden runtime cycle (`call_forms.py`)

- [x] Move `Py2APK/compiler_j/passes/call_forms.py` to
      `Py2APK/compiler_j/call_forms.py`.
- [x] Replace lazy imports in `Py2APK/compiler_j/types.py` with top-level
      imports and update imports in `module.py`, `indexer.py`,
      `async_await.py`, `generators.py`, and `passes/__init__.py`.

## Phase 3 — Break the 2-file test cycle and add cycle guard

- [x] Move `_find_jvm_tools` (`tests/test_print_call_and_bytes_text.py:267`)
      and `import shutil` into `tests/_compile_helpers.py`; remove the lazy
      import in `_run_jvm_case` and unused `import shutil` in
      `test_print_call_and_bytes_text.py`.
- [x] Update `test_print_call_and_bytes_text.py` and all 11 other test caller
      files to import `_find_jvm_tools` directly from `_compile_helpers` (no
      re-export shim), and replace the 5 copied tool lookups
      (`test_gzip_decompress.py`, `test_byte_slice.py`,
      `test_cli_compile_fstring.py`, two in `test_cli_compile_stdlib.py`).
- [x] Add `tests/test_import_cycles.py` (stdlib only) verifying 0 cycles
      across top-level, lazy, `TYPE_CHECKING`, and package `__init__` edges.

## Phase 4 — Docs, Verification & Closure

- [x] Update `docs/ast-passes.md` (`call_forms` path and `Ctx` from
      `registry`) and `docs/diagram.md` / `docs/diagram.html`; run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [x] Run `just check`, `just lint`, `just test`,
      `just test tests/test_import_cycles.py tests/test_ast_passes.py`,
      `PYTHONHASHSEED=0 just jasmin-diff` (0 diffs, then delete
      `.py2apk/jasmin-baseline.json`), and confirm `processor_names()` is
      unchanged.
- [x] Run `ripwire . --report` (confirm 0 cycles),
      `ripwire . --test-gate --format=lines`, and
      `ripwire . --quality-delta=BASE.. --format=lines`.
- [x] Record a grounded `sila memo` or `sila lesson`, run `sila facts verify`,
      write `goals/refactor-zero-cycles/evidence.md` with standalone
      `Verdict: PASS` and `sila/memory-writes/v1`, run
      `sila clean --repo --dry-run`, and run `sila handoff`.
- [x] Check all completed tasks `- [x]`, run `sila gate`, commit with
      `refactor(passes): eliminate compiler pass and test cycles (goals/refactor-zero-cycles/goal.md)`,
      certify via `sila goals certify`, run `sila goals`, commit receipts,
      and verify `sila goals --json` reports `implemented`, `verified`,
      `unverified_count: 0`, and clean `git status`.
