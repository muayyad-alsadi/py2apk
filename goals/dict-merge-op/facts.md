# Facts: Support dict merge operators `d1 | d2` and `d1 |= d2`

## Measured

2026-12-24, commit `fdd4f8a` (verified by multi-model critique):
- `d1 | d2` and `d1 |= d2` on typed dicts fail to compile with
  `arithmetic needs int or float`.
- `{} | d` fails earlier with `an empty dict has no key or value type`;
  `d | {}` sees `"null"` on the right.
- `{**d1, **d2}` already compiles, copies into a new `LinkedHashMap`,
  preserves insertion order, overrides duplicate keys from `d2`, and joins
  mixed value types (for example `{"x": 1} | {"y": "q"}` -> `dict[str, object]`).
- `d.update(e)` already emits `invokeinterface java/util/Map/putAll`.
- `self.d = a | b` (and `self.d = {**a, **b}`) fails with `unknown field 'd'`
  because Pass 1 field inference does not join dict types.

## Current State

- `_container_binop` (`Py2APK/compiler_j/containers.py:631`) handles `+` and
  `*` on lists, and `|`, `&`, `-`, `^` on sets, but not `|` on maps. Both
  callers are `_yield_or_add` (`Py2APK/compiler_j/expr.py:337`) and
  `_type_of_binop` (`Py2APK/compiler_j/expr.py:500`).
- `_yield_or_add` and `_type_of_binop` call `_number_type(node.left)` without
  guarding `_is_empty_container`, so `{}` on the left crashes before reaching
  `_container_binop`.
- `is_aug_assign` (`Py2APK/compiler_j/passes/statements.py:218`) already
  returns `False` for `ast.BitOr`, so `lower_aug_assign` does not rewrite `|=`.
- `_augmented_assign` (`Py2APK/compiler_j/module.py:455`) delegates `Name`
  targets to `_set_augmented_assign` (`Py2APK/compiler_j/module.py:467`),
  while `_place_augmented_assign` (`Py2APK/compiler_j/module.py:497`) rebinds
  `Attribute` and `Subscript` targets as `target = target | rhs`.
- `Py2APK/compiler_j/passes/closures.py:1258` and `:1823` rewrite boxed
  `nonlocal` and `global` `AugAssign` into `Assign(BinOp)`, which breaks
  in-place aliasing for `nonlocal d; d |= e` (and sets/lists).
- Pass 1 `_binop` (`Py2APK/compiler_j/infer.py:205`) and `_dict`
  (`Py2APK/compiler_j/infer.py:239`) do not join dict types for inferred
  fields.

## Constraints

- Lower typed `d1 | d2` in `_container_binop` by delegating to the existing
  dict literal unpacking form (`ast.Dict([None, None], [left, right])`) for
  both emit and type paths (keeps zero-overhead typed maps and joins mixed
  value types cleanly).
- For untyped `object | object` (e.g. values from `json.loads`), dispatch at
  runtime through `py2apk.operate` in `Py2APK/stdlib/py2apk.py` (supporting
  `Map` and `Set` union, raising `TypeError` otherwise; run
  `touch Py2APK/stdlib`).
- Accept both `LinkedHashMap` and `Map` (`_is_map`), not only `LinkedHashMap`.
- Handle `{}` on either side of `|` (copy the non-empty dict) and on the right
  of `|=` (no-op).
- `d1 |= d2` mutates `d1` in place via `Map/putAll` for `Name`, `Attribute`,
  `Subscript`, and boxed `nonlocal`/`global` targets. Evaluate the receiver
  and index once. Do not rebind non-property targets.
- For `@property` targets (`t.d |= x`, `t.s |= x`), evaluate the receiver
  once, mutate the container in place, and invoke the `@property` setter with
  the mutated reference (so copy-returning getters do not lose updates);
  reject read-only `@property` targets at compile time.
- Reject unsupported dict operators (`&`, `-`, `^`), non-dict operands
  (`d | 3`, `3 | d`), mixed key types, and incompatible `d |= rhs` value types
  with a clear compile error instead of `arithmetic needs int or float`.
- Writer lowering is used (not an AST pass) because `|` and `|=` dispatch
  depends on resolved map types and empty-dict typing.
- Coordinate the `passes/closures.py` fix with `list-iadd-inplace` (#38):
  whichever goal lands first makes the edit; the second adds tests only.
- Output matches CPython on `tests/idioms/dict_merge.py`. No new dependency.

## Non-Goals

Write these in `docs/not-covered.md`:
- `d |= [("a", 1)]` (iterable-of-pairs RHS): `dict.update()` rejects it today.
- Mixing `int` and `float` values (`({"x": 1} | {"y": 2.5})["x"]` prints `1.0`
  on the JVM vs `1` on CPython, matching `{**a, **b}` today).
- Unannotated `a = {}; a |= {...}`: the current error already tells the user
  to annotate the dict.
- Custom `__or__` / `__ior__` on user classes and dict subclasses (`Counter`,
  `OrderedDict`).

## Git Pin Points
- goal created: `98ca567`
- goal first verification passed: `8a2b216`
- goal last verification passed: `8a2b216`
