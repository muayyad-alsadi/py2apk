# Plan: Support `dict.popitem()`, `set.pop()`, and set operations on `dict.keys()`

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [ ] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [ ] Run `ripwire . --impact=SYM --format=lines --limit=20` for
      `_container_binop`, `_container_call`, `_set_augmented_assign`, and
      `_sortable_collection_element`.
- [ ] Add `tests/idioms/collection_pop_views.py`. Confirm that it fails. Do
      not print a tuple, because it prints with `[ ]`. Do not print a set of
      two items, because the order is different. Unpack, or use `sorted()`:
      - `popitem`: mixed types, `dict[int, int]`, `dict[str, str]`, a `None`
        key and value, a loop until empty, a new value for an old key, a
        statement, a field with an inferred type, and the empty `KeyError`
        (`e` and `repr(e)`);
      - `set.pop`: a set of one `int`, `float`, `str`, and `None`; a loop
        until empty, then `sorted`; the empty `KeyError`;
      - `d.keys()`: each operator on each side, with a set, `e.keys()`,
        `set()`, and a list; the four in-place forms; `isdisjoint` with a
        set, list, dict, and generator; `.add()` on the result, and the dict
        does not change; the live view;
      - `s.union(["a"])` and the other methods with a list and a view;
      - `(k, v) in d.items()`, `sorted` and `join` on views, a loop over
        `{1} | {"a"}`, `{"a"}.isdisjoint({1})`;
      - untyped `-`, `&`, `^` on sets and on ints; untyped `pop`, `popitem`,
        and `isdisjoint`; `dict.pop` and `list.pop` as before.
- [ ] Add rejection tests: `d.popitem(1)`, `s.pop(1)`, `d.keys().add(1)`,
      `d.keys().union(s)`, `d.values() - s`, `d.items() - s`, `{1} | [1]`,
      and `s |= [1]`.

## Phase 2 — Implementation

- [ ] `Py2APK/stdlib/py2apk.py`: add `set_pop` and `dict_popitem`. Let the
      set helpers take a `Collection`. Give `operate` the set cases for `-`,
      `&`, and `^`. Make `same`, `as_array`, and `represent` read a
      `Map.Entry` as a pair. Add the rows for `Iterator` and `Map$Entry` in
      `Py2APK/stdlib_cache.py`.
- [ ] `containers.py`: add `popitem` and `set.pop`, a method table for a view
      with only `isdisjoint`, the operators for a set, a view, and `set()`,
      the result type of "Decisions", and the untyped methods.
- [ ] `infer.py`: give the types of `popitem()`, `set.pop()`, `isdisjoint()`,
      and of `d.keys()` with an operator.
- [ ] `module.py`: accept a view in `_set_augmented_assign`, and reject a
      list.
- [ ] `expr.py`, `collections.py`, `comprehensions.py`, and `calls.py`:
      untyped operators, `sorted` on views, `in d.items()`, and `join` on
      views.

## Phase 3 — Verification and closure

- [ ] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_collections.py tests/test_cli_compile_compare.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `feat:`, certify, and reconcile `sila goals`.
