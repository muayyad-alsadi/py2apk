# Plan: Deepen compiler and stdlib hotspots and extract list promotion

Read [facts.md](facts.md) first. Depends on `refactor-zero-cycles` (#27).
Commit once per phase with its tests green.

## Phase 0 — Baseline and parity guards

- [x] Claim the goal lock (`sila goals claim refactor-compiler-hotspots`),
      confirm `refactor-zero-cycles` is closed, run `sila prime` and
      `sila recall "hotspot refactor calls module infer"`. Record results.
- [x] Run `PYTHONHASHSEED=0 just jasmin-snapshot` and confirm
      `PYTHONHASHSEED=0 just jasmin-diff` reports 0 diffs.
- [x] Save a snapshot copy of `~/.cache/py2apk/stdlib_j/` `.j` files for
      Phase 2 comparison (since `jasmin-snapshot` excludes stdlib).
- [x] Add missing JVM-vs-CPython parity tests **before** splitting:
      - NaN and +/-infinity with `+`, space, width, `010`, `,`, `%`, `E`,
        and explicit alignment in `tests/test_cli_compile_fstring.py`
      - `z` with `-0.0` and small negatives
      - `parse_float` error cases (`""`, `"."`, `"1__0"`, `"1e"`, `"1e+"`,
        `"1_"`) in `tests/test_cli_compile_stdlib.py`.

## Phase 1 — Deepen `calls.py` and `module.py` emitters (Card 2)

- [x] Run `ripwire . --impact=SYM --format=lines --limit=20` on
      `_emit_print_call`, `_hold_source_arguments`, `_compile_class`, and
      `_build_callable_signature`.
- [x] Split `_emit_print_call` (`Py2APK/compiler_j/calls.py:1006`, ccx 55)
      into order-preserving argument/keyword holding and thin stream/flush
      emitters, and split `_hold_source_arguments`
      (`Py2APK/compiler_j/calls.py:2751`, ccx 30). Target ccx < 15 on each.
- [x] Split `_compile_class` (`Py2APK/compiler_j/module.py:1637`, ccx 44)
      and `_build_callable_signature` (`Py2APK/compiler_j/module.py:225`,
      ccx 27) into focused helpers. Target ccx < 15 on each.
- [x] Verify 0 diffs from `PYTHONHASHSEED=0 just jasmin-diff`, `just check`,
      `just lint`, and
      `just test tests/test_print_call_and_bytes_text.py tests/test_cli_compile_calls.py tests/test_super_init.py tests/test_pythonic_types.py`;
      commit Phase 1.

## Phase 2 — Deepen float formatting and `parse_float` in `stdlib/py2apk.py` (Card 4)

- [x] Add shared sign and fill/alignment helpers in `Py2APK/stdlib/py2apk.py`
      (reused by `_fmt_float_core`, `fmt_int`, `_fmt_long`, and
      `_format_char_spec`), merge the NaN/infinity branches (passing the
      final zero-fill flag), and split `_fmt_float_core`
      (`Py2APK/stdlib/py2apk.py:2915`, ccx 53) to ccx < 15. Avoid tuple
      returns.
- [x] Split `parse_float` (`Py2APK/stdlib/py2apk.py:1290`, ccx 31) into
      focused scan/validation helpers with a shared error path (keep `None`
      check first and exact error text, target ccx < 15).
- [x] Run `touch Py2APK/stdlib`, compare `~/.cache/py2apk/stdlib_j/` `.j`
      files (only edited functions and new helpers may differ), and verify
      `just check`, `just lint`, and
      `just test tests/test_cli_compile_fstring.py tests/test_cli_compile_stdlib.py tests/test_print_call_and_bytes_text.py tests/test_pythonic_types.py`;
      commit Phase 2.

## Phase 3 — Extract `ast_util.py` and `list_promotion.py` (Card 3, two commits)

- [x] **3a (move only, 0 Jasmin diffs):** Run `ripwire . --callees=` on
      `compute_promoted_list_params` and `_scan_grown_scope`. Create
      `Py2APK/compiler_j/ast_util.py` (shared leaf helpers: `_Function`,
      `method_kind`, `_METHOD_KINDS`, `_subscript`, `_text`, `_own_nodes`,
      `_ERRORS`) and `Py2APK/compiler_j/list_promotion.py`
      (`PromotedListParams`, `compute_promoted_list_params`,
      `_scan_grown_scope`, `_scan_list_item`, `_resolve_call_targets`,
      `_grown_fields`, `_mark_grown`, `promote_list_annotation`,
      `promoted_list_params_of`, `has_promoted_list_return`,
      `function_list_param_facts`, and `_PROMOTED_*_ATTR`). Ensure zero
      imports from `infer.py`. Update `infer.py`, `indexer.py`, `module.py`,
      `cli_compile.py`, and `generators.py`. Verify 0 Jasmin diffs and 0
      cycles; commit 3a.
- [x] **3b (split to ccx < 15):** Split `_scan_grown_scope` (ccx 53),
      `compute_promoted_list_params` (ccx 46), `_scan_list_item` (ccx 43),
      and `_resolve_call_targets` (ccx 36) in `list_promotion.py` to ccx < 15.
      Verify `just check`, `just lint`, `PYTHONHASHSEED=0 just jasmin-diff`,
      and `just test tests/test_list_param_alias.py tests/test_cli_compile_collections.py tests/test_cli_compile_command.py tests/test_pythonic_types.py tests/test_ast_passes.py tests/test_cli_compile_stdlib.py`;
      commit 3b.

## Phase 4 — Verification, Evidence & Closure

- [x] Run `ripwire . --edit-check` on moved/refactored symbols,
      `ripwire . --test-gate --format=lines`,
      `ripwire . --quality-delta=BASE.. --format=lines` (confirm ccx < 15
      on all targets), `ripwire . --report` (0 cycles), and
      `just test tests/test_import_cycles.py`.
- [x] Delete `.py2apk/jasmin-baseline.json` and the temporary stdlib `.j`
      copy. Update `docs/diagram.md` and `docs/diagram.html`; run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [x] Record a grounded `sila memo` or `sila case`, run `sila facts verify`
      and `sila sync`, write `goals/refactor-compiler-hotspots/evidence.md`
      with before/after ccx numbers, standalone `Verdict: PASS`, and
      `sila/memory-writes/v1`. Run `sila clean --repo --dry-run` and
      `sila handoff`.
- [x] Check all completed tasks `- [x]`, run `sila gate`, commit final
      closure under `refactor:` with
      `(goals/refactor-compiler-hotspots/goal.md)`, certify via
      `sila goals certify`, run `sila goals`, commit receipts, and verify
      `sila goals --json` reports `implemented`, `verified`,
      `unverified_count: 0`, and clean `git status`.
