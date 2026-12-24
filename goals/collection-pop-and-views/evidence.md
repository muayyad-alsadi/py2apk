# Evidence: Support `dict.popitem()`, `set.pop()`, and set operations on `dict.keys()`

## Verification

- `just check`: PASS (0 diagnostics)
- `just lint`: PASS (0 errors)
- `just test` with 16 test files, with the 3 files of the plan: PASS
  (0 failed).
- `tests/idioms/collection_pop_views.py`: did not compile before the change.
  It now prints the same text on the JVM and on CPython.
- 15 forms with an error in `tests/test_cli_compile_collections.py`: each one
  stops with its message.
- `PYTHONHASHSEED=0 just jasmin-diff`: in the old programs, only the parameter
  types of the set helpers change. `list_iadd` and `closures_nested` differ
  only in the order of the box classes, which is not stable between runs.
- `ripwire . --doc-drift --legend=dict`: 148 before and after the change.
- `ripwire . --quality-delta`: 5 rows still gate, and only a human can accept
  them. All 5 are `short-horizon-churn` in `containers.py` and `py2apk.py`.
- A loop with `popitem()` empties a dict of 10000 keys in 0.24 s on the JVM of
  the desktop, and of 20000 keys in 1.1 s. A loop with `set.pop()` empties
  10000 items in 0.02 to 0.15 s.
- `sila gate`: PASS. It skipped its own test step, so the `just test` line
  above is the test evidence.

## Decisions

- The code is in the compiler, not in a pass (a departure from the SHOULD in
  `AGENTS.md`), because it needs resolved types.
- `s |= d.keys()` gives `s` a new set. An alias keeps the old set, as in
  CPython. The plan did not say this.
- `set_pop` uses a `for` loop, which calls the `Iterator`. So the catalog needs
  no `Iterator` row, but it needs the row for `Collection` and `Iterable`.
- `d.items()` also rejects `isdisjoint`, for the same reason as the operators.
- An untyped `|` on two sets gives a `HashSet`. It was a `LinkedHashSet`.

## Files that the goal did not list

- `Py2APK/compiler_j/generic.py`: tells `d.keys()` and `d.items()` apart by
  their types, for three compiler modules.
- `ty-stubs/java/util/__init__.pyi`: has `Map.Entry`, for `just check`.

`tests/test_cli_compile_compare.py` was in the list, and it did not need a
change.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "collection-pop-and-views",
  "prime": {"ran": true},
  "recall": [
    {"query": "dict popitem set pop empty KeyError", "matches": 5},
    {"query": "dict keys view set operators keySet retainAll", "matches": 5},
    {"query": "ClassCastException Map.Entry tuple checkcast Object array", "matches": 5}
  ],
  "memos": [],
  "lessons": [{"id": "fact_0b0dbcaa"}],
  "cases": [{"id": "fact_cd16ca52"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_6eaf7ac0db6f"}
}
```

Verdict: PASS
