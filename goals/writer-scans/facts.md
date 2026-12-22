# Facts: The scans of the Jasmin writer move to pass 2

## Measured

2026-12-22, commit `b1090ea`, OpenJDK 25.0.5.1.

This program:

```python
a = [1, 2, 3]
ls = [1, 2, 3]
ls.append(4)
d1 = {"a": "b"}
d2 = {"a": "b"}
d2["c"] = "d"
```

gives this Jasmin, written here as Java:

| Name | Java type | Why |
|---|---|---|
| `a` | `int[]` | never changes |
| `ls` | `ArrayList` of `Integer` | `append` |
| `d1`, `d2` | `LinkedHashMap` | a dict has one form only |

`x = 0`, then `x = None` in an `if`: the first line already makes an
`Integer` (`Integer.valueOf(0)`), because `hints.py` saw the `None`
before the writer wrote the first line.

## Current State

| Scan | Where | Needs Java types? | Uses |
|---|---|---|---|
| `_non_final_names` | `lambdas.py:907` | No | 6, in 4 files |
| `_classify_lists` | `collections.py:775` | Yes: `_accepts_list_array` (`collections.py:887`) checks which Java overload takes an array | `mutable_lists` 13 in 6 files, `field_list_ids` 6 in 3 files |
| `_hint_locals` and `_walk_types` | `hints.py`, 242 lines | Yes: it calls the writer's `_read_type`, `_type_of`, and `_inner_scope` | 5, in 3 files |

- `_classify_lists` walks the function two times, then loops over the
  list of calls that a list goes into (`collections.py:798`). Its set of
  growing lists only grows, so the loop ends after at most one round more
  than the number of list literals. It does not walk the tree again.
- List fields already use a fact on the tree: `$grown[T]`, written by
  `_mark_grown` (`infer.py:612`) in pass 1.
- `generator-try-except` saves and restores `non_final_locals`,
  `mutable_lists`, `field_list_ids`, and `local_hints` around each
  generator body. When this goal is done, that code can go.

## Where a fact goes on the tree

- A list that grows: `$grown[T]` as the annotation, as for fields.
- A local that changes its type: a normal annotation, such as
  `x: int | None = 0`.
- A local that gets a value two times: no annotation form exists. Keep a
  mark on the function node. `ast.unparse` does not show it.

## Risks

- **A second writer.** Two scans decide Java types. The processor must
  use the same type code as the writer, not a copy. If the code cannot
  be shared without a writer object, stop for that scan.
- **A wrong Java type.** A changed answer can stop a program that
  compiles now. The check of `ast-passes` (the same Jasmin, with the
  names of temporaries made equal) must show no change.

## Non-Goals

- A new choice of type, such as a short form for a dict that never
  changes.
- Changes to the results of a scan. Only the place moves.

## Git Pin Points
- goal created: `b1090ea`
