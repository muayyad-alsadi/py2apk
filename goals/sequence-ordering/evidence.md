# Evidence: Order lists, tuples, and bytes with `<`, `<=`, `>`, `>=`, `sorted`, `min`, and `max`

## Verification

- `just check`: PASS (0 diagnostics)
- `just lint`: PASS (0 errors)
- `just test` with the 4 test files of this goal: PASS (0 failed). The same
  command with 8 more files that use the changed code: PASS (0 failed).
- `tests/idioms/sequence_ordering.py`: did not compile before the change. It
  now prints the same text on the JVM and on CPython.
- The other 26 idioms that sort or compare: the same text on both.
- `PYTHONHASHSEED=0 just jasmin-diff`: only sorts and `str` orders change.
  `list_iadd` and `closures_nested` differ only in the order of the box
  classes, which is not stable between runs.
- `ripwire . --doc-drift --legend=dict`: no new drift against `2588af5`.
- `ripwire . --edit-check`: 0 incompatible callers for the symbols that
  changed.
- `ripwire . --quality-delta`: 7 rows still gate, and only a human can accept
  them. 6 are `short-horizon-churn` in `compare.py` and `py2apk.py`. 1 is
  `dead-code` for `compareTo` in `ty-stubs/java/lang/__init__.pyi`, a stub.
- A sort of 200,000 `str` takes about 0.15 s on the JVM of the desktop.
- `sila gate`: PASS.

## Decisions

- The code is in the compiler, not in a pass (a departure from the SHOULD in
  `AGENTS.md`), because it needs resolved types.
- An `ArrayList` beside a tuple is not rejected, as facts first said.
  `tuple(xs)` makes an `ArrayList` too, so the rule stopped correct code.
- `sorted` of `float`, `str`, and other items with no `key` calls one helper,
  `sort_items`. So the compiler adds no comparator class for each call.

## Files that the goal did not list

- `Py2APK/compiler_j/generators.py`: reads a growing list out of a list. The
  `min` and `max` of such lists stopped with an error with no line.
- `Py2APK/compiler_j/builtins.py`: `min` and `max` keep the item type of the
  best list.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "sequence-ordering",
  "prime": {"ran": true},
  "recall": [
    {"query": "order lists tuples a number is needed ClassCastException", "matches": 5},
    {"query": "Comparison method violates its general contract NaN sort", "matches": 5},
    {"query": "String compareTo code point surrogate order", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_529e7aaa"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_ac3db3aac157"}
}
```

Verdict: PASS
