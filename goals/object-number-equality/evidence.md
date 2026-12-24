# Evidence: Compare numbers by exact value, and stop the wraparound of literal `**` and `<<`

## Verification

- `just check`: PASS (0 diagnostics)
- `just lint`: PASS (0 errors)
- `just test` with the 5 test files of this goal: PASS (0 failed). The same
  command with 7 more files that use the changed code: PASS (0 failed).
- `tests/idioms/object_number_equality.py`: did not compile before the
  change. It now prints the same text on the JVM and on CPython.
- `PYTHONHASHSEED=0 just jasmin-diff`: 11 files of 397 differ.
  - `compare_float_str`, `dataclass_property`, `local_inner_ops`,
    `set_comparisons`, and `Weather.j` have the new forms of this goal.
  - `closures_nested` and `list_iadd` differ only in the order of the box
    classes. For `closures_nested`, commit `0ac6c66` also gives a different
    order in each run.
- `ripwire . --doc-drift --legend=dict`: no drift in `docs/covered.md` and
  `docs/not-covered.md`. 15 `file:line` references in the records of six
  closed goals moved, because the code above them grew. They stay as they
  are: they describe the code of their own commit.
- `ripwire . --edit-check`: 0 incompatible callers for the symbols that
  changed.
- `ripwire . --quality-delta`: 4 rows still gate. All are
  `short-horizon-churn` (`_CompilerCore`, `_expression_as`,
  `_CompareMixin`, `_comparison_operands`). They say that the lines are
  young, not that the code is wrong. Only a human can accept them. The
  complexity and duplication rows that gated are fixed.
- `sila gate`: PASS.

## Files that the goal did not list

- `Py2APK/compiler_j/collections.py` and `module.py`: literals, `|=`, and
  `update` also insert keys, so they need the form that the container holds.
- `Py2APK/compiler_j/infer.py`: `long` joins the number types.
- `Py2APK/compiler_j/passes/call_forms.py`: a literal `**` or `<<` becomes
  its value in a pass.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "object-number-equality",
  "prime": {"ran": true},
  "recall": [
    {"query": "Object equality number int float Integer equals Double boxed ==", "matches": 5},
    {"query": "int ** int overflow wraparound long l2i Math.pow", "matches": 5},
    {"query": "Java HashMap key 1 and 1.0 different hash lookup", "matches": 5}
  ],
  "memos": [],
  "lessons": [{"id": "fact_13d72760"}],
  "cases": [],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_62d404a32d83"}
}
```

Verdict: PASS
