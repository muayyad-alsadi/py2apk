# Facts: Deepen compiler and stdlib hotspots and extract list promotion

Source: `docs/diagram.md` Part 2 (Card 2, Card 3, and Card 4), verified with
`ripwire` at commit `0ac31a1`.

## Current State (Verified)

`ripwire . --hotspots --legend=dict` ranks these as the top 4 churn x
complexity files in the repository:

1. **`Py2APK/compiler_j/calls.py`** (rank #1, score `44804`, churn `46`):
   - `_emit_print_call` (`Py2APK/compiler_j/calls.py:1006`, ccx `55`)
   - `_hold_source_arguments` (`Py2APK/compiler_j/calls.py:2751`, ccx `30`)
2. **`Py2APK/compiler_j/module.py`** (rank #2, score `33201`, churn `51`):
   - `_compile_class` (`Py2APK/compiler_j/module.py:1637`, ccx `44`)
   - `_build_callable_signature` (`Py2APK/compiler_j/module.py:225`, ccx `27`)
3. **`Py2APK/stdlib/py2apk.py`** (rank #3, score `25922`, churn `26`, ccx `997`):
   - `_fmt_float_core` (`Py2APK/stdlib/py2apk.py:2915`, ccx `53`)
   - `parse_float` (`Py2APK/stdlib/py2apk.py:1290`, ccx `31`)
4. **`Py2APK/compiler_j/infer.py`** (rank #4, highest total ccx `1114`):
   - `_scan_grown_scope` (`Py2APK/compiler_j/infer.py:1447`, ccx `53`)
   - `compute_promoted_list_params` (`Py2APK/compiler_j/infer.py:2280`, ccx `46`)
   - `_scan_list_item` (`Py2APK/compiler_j/infer.py:1889`, ccx `43`)
   - `_resolve_call_targets` (`Py2APK/compiler_j/infer.py:2223`, ccx `36`)
   - Public promotion readers: `promote_list_annotation`,
     `promoted_list_params_of`, `has_promoted_list_return`, and
     `function_list_param_facts` (imported by `Py2APK/cli_compile.py`).

## Architectural Invariants & Traps

- **Zero dependency cycles:** Move shared leaf helpers (`_Function`,
  `method_kind`, `_METHOD_KINDS`, `_subscript`, `_text`, `_own_nodes`,
  `_ERRORS`) into `Py2APK/compiler_j/ast_util.py` so `list_promotion.py` has
  zero imports from `infer.py`. Update importers in `infer.py`, `indexer.py`,
  `module.py`, `cli_compile.py`, and `generators.py`.
- **Keep `infer_types` order:** `_grown_fields`, then `_infer_class`,
  `_add_constructor`, and `_mark_grown` per class, then
  `compute_promoted_list_params`.
- **Order-preserving `_emit_print_call`:** `_hold_value` emits Jasmin (it is
  NOT pure), `file=` is evaluated and popped in source order, and `flush` is
  held as `Z`. Preserve exact left-to-right emission order.
- **Keep `_compile_class` order:** Preserve error checks, `self.methods`
  writes, and emitted member order.
- **`_fmt_float_core` & `stdlib/py2apk.py` subset:** NaN and infinity ignore
  `grouping` when choosing zero-fill, whereas finite values do not (pass the
  final zero-fill flag to a shared helper). Avoid tuple returns in new
  `stdlib/py2apk.py` helpers so Py2APK compiles them cleanly. Always run
  `touch Py2APK/stdlib`.
- **Target complexity bar:** Bring all refactored targets and new helpers
  below ccx 15 (the repo's own bar).
- **No behavior change:** 0 `just jasmin-diff` diffs on Phases 1 and 3a, and
  stdlib `.j` snapshot diffs only in edited functions/helpers in Phase 2.

## Out of Scope (With Reason)

- `_note_target` (`hints.py`, ccx 66) and `_resolve_captures`
  (`passes/closures.py`, ccx 57): outside the top-4 churn x complexity
  hotspot files of Cards 2–4.

## Git Pin Points
- goal created: `ee0452b`
- goal claimed: `c40e7b1`
- goal first verification passed: `0c558a6`
- goal last verification passed: `0c558a6`
