# Facts: Property setter, in-place set operators, and slice assignment

## Measured

2026-12-22, commit `98ca567`, OpenJDK 25.0.5.1. Measured with
`_run_program` on the JVM against CPython.

| Program | Result now |
|---|---|
| `a \| b`, `a & b`, `a - b` on typed sets | Compiles and runs (`containers.py:638` via `set_union`, `set_both`, `set_minus`) |
| `a ^ b` and `a ^= b` on sets | Error: `a set has the operators \|, &, and -` |
| `sorted(a)` and `sorted(a \| b)` on sets | Error: `sorted() needs an array or a list` |
| `c = a; a \|= {3}` (and `f(a)` param, `c = t.s; t.s \|= {2}`) | **Silent wrong output:** rebinds `a` instead of mutating (`3 2` vs CPython `3 3`) |
| `@v.setter` declared on a class | Fails at decorator / overwrites `@property` in indexer and `self.methods` |
| `self.v = 7` on a getter-only `@property` | **Silent wrong output:** infers a hidden field `v` and prints `1` instead of erroring |
| `t.v = 7` on a getter-only `@property` | Error: `unknown field 'v'` (should say property has no setter) |
| `items[0:2] = [9]` on a local list or field | Error: slice assignment unsupported (`test_cli_compile_collections.py:274`) |
| `del items[0:2]` | Error: slice deletion unsupported |

## Current State

- `_container_binop` (`Py2APK/compiler_j/containers.py:626`) already
  implements `|`, `&`, and `-` on `_HASH_SET` using `set_union`,
  `set_both`, and `set_minus` in `Py2APK/stdlib/py2apk.py:307`.
  `docs/not-covered.md:101` is stale and still lists `|`, `&`, `-`.
- `_augmented_assign` (`Py2APK/compiler_j/module.py:453`) for names and
  `lower_aug_assign` (`Py2APK/compiler_j/passes/statements.py:225`) for
  fields/items currently lower `|=` to `a = a | b`, which breaks aliases.
- `_property` (`Py2APK/compiler_j/calls.py:1171`) already resolves
  `@property` reads across base classes. `LocalType` (`types.py:47`) and
  `indexer.py:405` track `properties`, not setters; `module.py:1148`
  keys methods by name, so `@v.setter def v` overwrites `@property def v`.
  `_field_place` (`places.py:158`) does not check properties on `self`.
- Local lists (`items = [1, 2, 3]`) compile as fixed Java arrays (`[I`)
  unless marked grown by `_changed_names` / `_classify_lists`
  (`collections.py:775`) and `_grown_fields` (`infer.py:890`). List
  parameters are also fixed arrays.
- `lower()` (`Py2APK/compiler_j/compiler.py:72`) receives only the AST
  and source path (no `project`, `catalog`, or storage kind).

## Decision: Writer vs Pass 2 processors

The three new forms and the three existing typed writer rewrites stay in
the Jasmin writer:

1. **New forms (setters, in-place sets, slice assignment):** need
   cross-file `project` lookup, Java expression types (`_type_of`), and
   list storage kind (`ArrayList` vs `[T`). Duplicating `_type_of` in
   Pass 2 adds complexity without removing writer code.
2. **`_zip_call` (`builtins.py:318`):** Pass 2's `lower_map_multi`
   creates `zip(...)` calls after children are visited, so the writer
   must keep `_zip_call`.
3. **`_each_value` (`builtins.py:204`):** used by `sum`, `any`, `all`,
   `min`, `max`, and `async_await.py:563`, and lazy positions (`x and
   any(...)`) cannot hoist with `ctx.before`, so the writer must keep it.
4. **`_times_minus_one` (`expr.py:164`):** applies only to `object`
   values and needs exact Java types.

This keeps `Ctx` unchanged in this goal (`async-suspend` is the sole
owner of `ctx.before`).

## Rules from CPython

- `a | b`, `a & b`, `a - b`, `a ^ b` make a new set.
- `a |= b`, `a &= b`, `a -= b`, `a ^= b` mutate `a` in place (aliases
  see the change, and `a ^= a` empties `a` safely).
- `items[i:j] = values` mutates `items` in place, can change length, and
  copies `values` first so `items[0:2] = items` works.
- `del items[i:j]` removes the slice (same as `items[i:j] = []`).
- A setter runs for `t.v = x`, `self.v = x` (including `__init__`), and
  `t.v += x` (evaluating the receiver once). Assigning to a read-only
  `@property` raises a compile error.

## Non-Goals

- `frozenset`, `bytearray`, `@v.deleter`, `slice()`, `a[1, 2]`, and
  stepped slice assignment (`items[::2] = ...`, rejected with a clear
  compile error).
- In-place list `a += b` aliasing bug: tracked in
  [list-iadd-inplace](../list-iadd-inplace/goal.md).
- Set comparison operators (`<=`, `<`, `>=`, `>`): tracked in
  [set-comparisons](../set-comparisons/goal.md).
- Dict merge operators (`d1 | d2`, `d1 |= d2`): tracked in
  [dict-merge-op](../dict-merge-op/goal.md).
- `ctx.before(stmt)`: owned by [async-suspend](../async-suspend/plan.md).

## Git Pin Points
- goal created: `903184c`
- goal claimed: `c119e9b`
- goal first verification passed: `3b91162`
- goal last verification passed: `3b91162`
