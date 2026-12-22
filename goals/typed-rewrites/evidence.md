# Evidence: Property setter, in-place set operators, and slice assignment

Verdict: PASS

## Summary

Implemented property setters with read-only guard, in-place set operators
and set methods, `sorted()` on sets and dicts, and in-place list slice
assignment and slice deletion:

- **In-place set operators, set methods, and `sorted(set/dict)`** (`3a23ece`):
  - Guarded `is_aug_assign` (`Py2APK/compiler_j/passes/statements.py`) so
    `|=`, `&=`, `-=`, and `^=` reach `_augmented_assign`
    (`Py2APK/compiler_j/module.py`) and mutate `HashSet` in place via
    `addAll`, `retainAll`, `removeAll`, and `py2apk.set_xor_update`
    (preserving aliases and handling `a ^= a` safely). Non-set attribute
    and subscript augmented assignments evaluate receiver/index once via
    `_place_augmented_assign`.
  - Added `a ^ b` (`set_either`) and set methods (`symmetric_difference`,
    `issubset`, `issuperset`, `isdisjoint`, `intersection_update`,
    `difference_update`, `symmetric_difference_update`) in
    `Py2APK/stdlib/py2apk.py` and `Py2APK/compiler_j/containers.py`.
  - Extended `_sequence_pair` and `_emit_sorted`
    (`Py2APK/compiler_j/collections.py`) so `sorted(set)` (including
    `sorted(a | b)`, `sorted(a.union(b))`) and `sorted(dict)` copy into a
    fresh `ArrayList` before sorting.
- **Property setters and read-only guard** (`44b9dff`):
  - Accepted `@<name>.setter` in `method_kind` (`Py2APK/compiler_j/infer.py`),
    `LocalType.setters` (`Py2APK/compiler_j/types.py`), `indexer.py`, and
    `module.py`, storing setters under mangled `$set$<name>` so getters and
    setters remain distinct across inheritance and cross-file callers.
  - Prevented field inference (`_infer_fields` in `infer.py` and
    `_declare_field` in `module.py`) from creating a hidden field when the
    class or any base class declares a `@property` of that name.
  - Added `_property_setter` in `Py2APK/compiler_j/places.py` (used by
    `_field_place`, `_held_number`, and `_store_attribute`) to invoke the
    setter for `t.v = x`, `self.v = x`, `t.v += x`, and chained assignment,
    and to raise `property 'v' has no setter` on read-only properties.
- **Slice assignment and slice deletion** (`aeb1a72`):
  - Marked slice-assigned local lists and list fields as grown in
    `_changed_names` (`collections.py`) and `_grown_fields` (`infer.py`).
  - Added `list_slice_assign` in `Py2APK/stdlib/py2apk.py` (reusing
    `slice_start` and `slice_stop`, copying the RHS first for self-slice
    safety).
  - Lowered `del items[i:j]` to `items[i:j] = []` in `lower_del_subscript`
    (`statements.py`) and emitted `list_slice_assign` in `_slice_store`
    (`collections.py`), rejecting stepped slices, `bytes`, and fixed arrays.

## Departure from `AGENTS.md` Processor Guideline

Per `goals/typed-rewrites/goal.md` and `goals/typed-rewrites/facts.md`,
this goal departs from the `AGENTS.md` `SHOULD` to implement new Python
forms as Pass 2 AST processors:

- The three new forms (property setters, in-place set operators, and slice
  assignment) stay in the Jasmin writer because they require cross-file
  `project` lookup, Java expression types (`_type_of`), and list storage
  kind (`ArrayList` vs `[T`). Pass 2 (`lower`) receives only the AST and
  source path.
- The three existing typed writer rewrites (`_zip_call`, `_each_value`,
  `_times_minus_one`) also stay in the writer: Pass 2's `lower_map_multi`
  creates `zip(...)` after children are visited; `_each_value` serves
  `sum`/`any`/`all`/`min`/`max`/`async_await` including lazy positions
  (`x and any(...)`) that cannot hoist; and `_times_minus_one` applies
  only to `object` values needing exact Java types.
- `Ctx` was not modified (`async-suspend` owns `ctx.before`).

## Verification Receipts

| Check | Command | Result |
|---|---|---|
| Type check | `just check` | PASS (`All checks passed!`) |
| Lint | `just lint` | PASS (`All checks passed!`) |
| Jasmin diff | `just jasmin-diff` | PASS (`Jasmin diff OK: 210 files checked (0 allowlisted)`) |
| Targeted tests | `test_cli_compile_collections.py` (26), `test_byte_slice.py` (5), `test_ast_passes.py` (10), JVM-vs-CPython parity for `typed_setters.py`, `typed_sets.py`, `typed_slices.py` | PASS (100% match with CPython under `java -Xverify:all`) |
| Full test suite | `python3 -m unittest discover -s tests -v` | 381 tests in 409.9s: 373 passed (including all idioms in `test_pythonic_types`); 8 pre-existing failures in `templates/*/pyproject.toml` (`ty` warning: `unused-awaitable` renamed to `unused-coroutine`), unrelated to this goal |
| Doc drift | `ripwire . --doc-drift --legend=compact` | 0 drift in `docs/covered.md`, `docs/not-covered.md`, `goals/typed-rewrites/facts.md`, and `goals/typed-rewrites/plan.md` |
| Quality delta | `ripwire . --quality-delta --legend=compact` | PASS (`regressions="0" minor="0" gating="0"`) |
| Facts verify | `sila facts verify` | PASS (exit code 0, `176 / 176 blocks verified`, violation delta 0) |
| Clean dry-run | `sila clean --repo --dry-run` | No goal residue (only standard `.ruff_cache` and `__pycache__`) |

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "typed-rewrites",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "property setter", "matches": 5},
    {"query": "set operators", "matches": 5},
    {"query": "slice", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [
    {"id": "fact_51ed28f7"}
  ],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_e342c8a623c6"
  }
}
```
