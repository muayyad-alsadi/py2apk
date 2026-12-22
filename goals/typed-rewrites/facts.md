# Facts: Property setter, set operators, and slice assignment

## Measured

2026-12-21, commit `903184c`, OpenJDK 25.0.5.1, with `_run_program` of
`tests/test_python_idioms.py`.

| Program | Result now |
|---|---|
| `t.v = 5`, with `@v.setter` on the class | `unknown field 'v' of LMain/T;` |
| `sorted(a \| b)` with two sets | `sorted() needs an array or a list` |
| `items[0:2] = [9]` | `a slice is only supported as a for iterable` |

## Current State

- `@property` with a getter compiles. The setter does not.
- `infer_types` writes the type of a name into the tree when the value
  makes it clear. It does not keep the type of each expression.
- `_local_types` (`Py2APK/compiler_j/infer.py:270`) gives the types of
  the locals of one function.
- A parameter that is a list is an array. A slice assignment that changes
  the length cannot work on it. The error must say this.

- Three rewrites in the writer need a type, so `ast-passes` left them
  there. `_zip_call` (`builtins.py:349`) needs the type of the result.
  `_each_value` (`builtins.py:235`) needs it, and `any` and `all` stop
  early with a jump (`_jump_node`). `_times_minus_one` (`expr.py:108`)
  is used for some types only. Each has tests now.

## Open question for Phase 1

Can a processor get the type of `t`, `a`, and `items` at each place of
the test file, and the types that the three rewrites need? If not, the
work goes to the Jasmin writer (see goal.md).

## Rules from CPython

- `a | b` makes a new set. `a |= b` changes `a`.
- `items[i:j] = values` can change the length of the list.
- A setter runs for `t.v = x`, and also for `t.v += x`, after the getter.

## Non-Goals

- `frozenset` and `bytearray`.
- A property deleter.
- `slice()` and `a[1, 2]`.

## Git Pin Points
- goal created: `903184c`
