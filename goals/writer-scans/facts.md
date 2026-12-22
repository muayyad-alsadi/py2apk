# Facts: Untyped function scans move to pass 2

## Measured

2026-12-22, commit `d15107e` (prerequisites `ast-passes`,
`generator-try-except`, and `typed-rewrites` are all complete).

### Current bugs found during critique

1. **`just jasmin-snapshot` and `just jasmin-diff` import `site-packages`.**
   Both recipes in `justfile:23` and `justfile:82` insert `"tests"` into
   `sys.path` without inserting `"."`, so they import the installed
   `Py2APK` instead of the working tree (failing at `typed_sets.py:15`
   on HEAD). Adding `"."` fixes it and snapshots 218 files cleanly.
2. **`_compile_async_method` omits `local_hints` save/restore.**
   `Py2APK/compiler_j/async_await.py:740` saves/restores
   `non_final_locals`, `mutable_lists`, and `field_list_ids`, but omits
   `local_hints`.
3. **Five valid programs are refused today because of scan gaps:**
   - List made in `try`, then `append` -> refused.
   - List made in `with`, then `append` -> refused.
   - `append` in a `@contextmanager` -> refused.
   - `items = []` in a `@contextmanager` -> refused.
   - `x = None`, then a string, in a `@contextmanager` -> refused.
   (A sixth case, `a = b = [1]; a.append(2)`, is tracked separately in
   [chained-list-assign](../chained-list-assign/goal.md).)

## Current State

- `_classify_lists` (`Py2APK/compiler_j/collections.py:848`) has three
  callers, all on function bodies (`module.py:1747`,
  `async_await.py:893`, `generators.py:852`). It calls `_hint_locals`
  at `collections.py:884`, and `hints.py` reads `mutable_lists` at
  lines 161, 205, and 217.
- `_accepts_list_array` (`collections.py:959`) calls
  `_signature_for_call` (`calls.py:1474`) and `_preview_type`
  (`collections.py:1014`), which need `preview_locals`,
  `class_internal`, `imports`, `project`, and `_find_method`.
- `_walk_types` (`hints.py:111`) uses `_type_of`, `_declare`,
  `_inner_scope`, and `method_result`.
- `_mark_grown` (`infer.py:632`) writes `$grown[T]` on list fields in
  pass 1. For locals, `$grown[T]` cannot annotate tuple targets
  (`a, n = [1], 2`), `:=`, or `for` targets, and `field_list_ids`
  tracks inline `self.x = [1, 2]` literals (`collections.py:630`).
- Save/restore sites for scan state exist in four places:
  `module.py:1691` (`_compile_special_method`), `async_await.py:740`
  (`_compile_async_method`), `generators.py:650` (`_context_body`), and
  `generators.py:839` (`_compile_generator_body`).
- `Ctx.in_async_function` (`passes/__init__.py:176`) is restored before
  function-node processors run, so `function_facts` checks
  `isinstance(node, ast.AsyncFunctionDef)`.

## Decision: Untyped facts in pass 2, typed decisions in writer

1. **Untyped scans move to pass 2 (`function_facts`):**
   - `_non_final_names` -> frozen dataclass field on the function node.
   - `_note_list_assignments` and `_note_list_uses` -> frozen dataclass
     fields on the function node; field list literals marked directly on
     their `ast.List` node (removing `field_list_ids`).
   - `_unclear_names` -> frozen dataclass field on the function node.
2. **Typed decisions stay in the writer:**
   - `_accepts_list_array` and `_walk_types` need live writer state
     (`_type_of`, `_declare`, `project`, `imports`, `class_internal`).
   - Pack the remaining per-body typed writer state (`mutable_lists` and
     `local_hints`) into one per-body state object, so save/restore is
     one line at each body site and `_compile_async_method` cannot omit
     `local_hints`.
3. **Why not `$grown[T]` or `AnnAssign` on locals:**
   Tuple targets (`a, n = [1], 2`), `:=`, `for` targets, `if`-only
   assignments, and `AugAssign` cannot carry `AnnAssign` without
   breaking or distorting the AST. Storing untyped facts in one frozen
   dataclass avoids both problems and keeps `ast.unparse` clean.

## Constraints

- Phases 2–4 are pure refactors: `just jasmin-diff` must report zero
  diff across all idioms and templates (218+ files).
- Phase 5 (`fix:` commit) fixes only the five scan bugs above; existing
  snapshots stay identical.
- `function_facts` runs last on each function node (enforced by a
  registration-order test) and is idempotent across two `run_pass2`
  runs (checked by comparing the attached facts, since `ast.dump`
  ignores custom attributes).
- `just check`, `just lint`, and `ripwire --doc-drift` stay green.
- No new dependency.

## Non-Goals

- Moving typed overload/type inference (`_accepts_list_array`,
  `_walk_types`) out of the writer or building a second type engine in
  pass 2.
- New type choices (such as a compact form for unchanged dicts).
- Chained list assignment `a = b = [1]; a.append(2)`: tracked in
  [chained-list-assign](../chained-list-assign/goal.md).

## Git Pin Points
- goal created: `b1090ea`
- goal first verification passed: `bafd247`
- goal last verification passed: `bafd247`
