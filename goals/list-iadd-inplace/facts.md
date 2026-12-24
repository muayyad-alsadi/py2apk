# Facts: Mutate lists in place for `a += b` and `a *= n` instead of rebinding

## Measured

2026-12-24, OpenJDK 25.0.5.1 + CPython (90 JVM probes):
- `a = [1]; b = a; a += [2]; print(b)` prints `[1]` on JVM vs `[1, 2]`
  on CPython (same bug for `a *= 2`, `t.items += [2]`, `xs[0] += [2]`,
  and `nonlocal` lists/sets).
- `a = (1, 2); b = a; a += (3,)` is correct today (`b` keeps 2 items),
  but naive `ArrayList` classification turns tuples into `ArrayList` and
  silently mutates `b`!
- `a.extend([])` fails today with `an empty list has no element type`,
  so `a += []` must be handled explicitly as a no-op.
- `def f(xs: list[int]): xs += [2]; return xs` works today (rebind);
  keeping rebind for `list[T]` parameters avoids breaking working code
  until `list-param-alias` (#42) lands.
- `d['k'] += [2]` and `g[0] += [5]` store inner lists as arrays today.
- `self.items: list[int] = [1]` in `__init__` fails to compile when
  grown (`append`/`+=`), and `b = t.items; b.append(2)` fails to mark
  `items` as a growable `ArrayList`.

## Current State

- `_changed_names` (`Py2APK/compiler_j/passes/facts.py:229`) and
  `_grown_fields` (`Py2APK/compiler_j/infer.py:902`) ALREADY mark
  `ast.AugAssign` targets as grown.
- `_augmented_assign` (`Py2APK/compiler_j/module.py:455`) and
  `_place_augmented_assign` (`module.py:498`) handle writer-side
  augmented assignment, while `is_aug_assign` / `lower_aug_assign`
  (`Py2APK/compiler_j/passes/statements.py:218`, `:229`) currently
  rewrite `Attribute` and `Subscript` `+=` into `Assign(BinOp)` before
  the writer sees them.
- `_ClosureRewriter._rewrite_stmt` (`passes/closures.py:1258`) and
  `closures.py:1823` also rewrite `AugAssign` on boxed `nonlocal` /
  `global` names into `Assign(BinOp)` (breaking both list `+=` and
  `nonlocal` set `|=`).
- `_CollectionsMixin._classify_lists` is at `collections.py:816`;
  `_emit_collection` (`containers.py:369`) handles arrays, tuples,
  ranges, sets, dicts, generators, and self-append (`a.addAll(a)`).
- `hints.py:97` handles `AugAssign` via `BinOp` rather than
  `_sequence_element` (needed for `a = []; a += range(2)`).
- `docs/covered.md:174` still says `a += b` follows `a = a + b`.

## Constraints

- Mutate ONLY growable `ArrayList` targets (`_list_element(target_type)`
  is not `None`, excluding `[B` `bytes`, tuples, `str`, numbers, and
  `list[T]` array parameters).
- Tuples (`a = (1, 2); b = a; a += (3,)`) MUST still rebind, never
  mutate `b`.
- `a += []` is a no-op (fix `extend([])`), and `a *= n` (via
  `list_irepeat` in `py2apk.py`) copies a snapshot before looping and
  empties the list when `n <= 0`.
- For fields/subscripts/properties, evaluate receiver and index once,
  mutate the loaded `ArrayList`, and store back.
- Keep `list[T]` parameter rebind documented until `list-param-alias`
  (#42) lands.
- No new dependency.

## Non-Goals

- `list[T]` parameter aliasing: tracked in
  [list-param-alias](../list-param-alias/goal.md).
- `a = b = [1]; a.append(2)`: tracked in
  [chained-list-assign](../chained-list-assign/goal.md).
- `dict |= other`: tracked in [dict-merge-op](../dict-merge-op/goal.md).
- `a += (len(a) for ...)` reading a list while growing (document limit).

## Git Pin Points
- goal created: `64812b4`
- goal first verification passed: `8a2b216`
- goal last verification passed: `8a2b216`
