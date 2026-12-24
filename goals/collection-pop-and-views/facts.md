# Facts: Support `dict.popitem()`, `set.pop()`, and set operations on `dict.keys()`

## Measured

2026-12-25, commit `7931c01`, JVM and CPython:
- `d.popitem()`, `d.keys().isdisjoint(x)`, and `pop` on an `object` set or
  dict: `unsupported expression Call`. `s.pop()`:
  `unknown method signature java/util/HashSet.pop`.
- `d.keys() - s`, `s - d.keys()`, `d.keys() | e.keys()`, `d.keys() | ["b"]`,
  and `s - set()`: `arithmetic needs int or float`.
- `s -= d.keys()`, `s.difference(d.keys())`, and `s.union(["a"])`:
  `value has type ..., expected Ljava/util/HashSet;`.
- `for x in {1} | {"a"}` stops with `ClassCastException`.
- `("x", 1) in d.items()` is `False`. CPython gives `True`.
- `sorted(d.keys())`, `sorted(d.values())`, and `",".join(d.keys())` fail to
  compile.
- `{"a"}.isdisjoint({1, 2})` fails to compile. CPython gives `True`.
- `a - b` on two `object` sets stops with
  `ClassCastException: arithmetic needs two numbers`. `a | b` works.
- These already match CPython, and must stay: `k = d.keys()` is a live view;
  `d.keys() == s` and `<=`; `len`, `in`, `for`, `list`, `set`, and `bool` on
  a view; `s.isdisjoint(d.keys())`; `s.update(d.keys())`.
- A prototype passed the idioms and the collections and compare tests (7
  files, about 114 lines).

## Current state

- `d.keys()` has the type `java.util.Set`, and a set is a `HashSet`.
  `_container_binop` in `Py2APK/compiler_j/containers.py` accepts only two
  `HashSet`, and returns the type of the left side. `_SET_METHODS` is only
  for a `HashSet`.
- `set_union`, `set_both`, `set_minus`, and `set_either` in
  `Py2APK/stdlib/py2apk.py` take two `HashSet`.
- `_Reader` in `Py2APK/compiler_j/infer.py` does not know these calls, so
  `self.p = d.popitem()` fails with `unknown field 'p'`.
- `_UNTYPED_METHODS` has no `pop` and no `popitem`.
- A mixed tuple is an `Object[]`, but a `tuple[str, str]` is a `String[]`.

## Decisions

- `popitem()` removes the last inserted pair. A new value for an old key
  does not move the key. The result type is `_tuple_type((key, value))`. The
  helper returns `[key, value]`, and the compiler builds the tuple from it,
  so `dict[int, int]` gives a real `tuple[int, int]`. Never return the
  `Map.Entry`. Do not use `LinkedHashMap.lastEntry()`: it needs a new JDK and
  a new Android.
- Finding the last key costs a walk over the keys. Measure a loop that
  empties a dict of 10000 keys, and write the time in `docs/covered.md`.
- `set.pop()` uses the `Iterator` of the set, so it does not copy the set.
- The messages are `popitem(): dictionary is empty` and
  `pop from an empty set`. Test for an empty container with the size, because
  a key can be `None`.
- A view stays `Map.keySet()`. An operator gives a new `HashSet`, and the
  dict does not change.
- `s |= d.keys()` gives `s` a new set, and another name keeps the old set.
  CPython does the same, because `set.__ior__` accepts only a set.
- `d.keys()` with an operator accepts any iterable on either side, as in
  CPython. A `set` with an operator needs a set or a view: `{1} | [1]` and
  `s |= [1]` stay errors. The set methods accept any iterable.
- `|` and `^` on two item types give `set[object]`. `-` keeps the type of the
  left side.
- `d.keys()` has no `add`, `pop`, or `union`, as in CPython.
- `same`, `as_array`, and `represent` read a `Map.Entry` as a pair.
- Untyped `&` and `^` must work for `int` and for sets.
- The code stays in the compiler, not in a pass (a departure from the SHOULD
  in `AGENTS.md`), because it needs resolved types. Write this in
  `evidence.md`.

## Constraints

- Run `touch Py2APK/stdlib` after each edit there, and confirm that the
  stdlib compiled.
- A Java method that is new to `Py2APK/stdlib/py2apk.py` needs a row in
  `Py2APK/stdlib_cache.py`.
- No new dependency.

## Known limits (write them in `docs/not-covered.md`)

- Set operators on `d.items()` need tuples with a hash by value. The goal
  `compiler-gaps` has it. Until then, reject them with
  `dict.items() has no set operators`. With the operators simply enabled,
  `d.items() - {("a", 1)}` removed nothing.
- `print(d.keys())` does not print `dict_keys([...])`. The goal
  `compiler-gaps` has it.

## Git Pin Points
- goal created: `d4331db`
- goal claimed: `6c56b1e`
- goal first verification passed: `6a12046`
- goal last verification passed: `6a12046`
