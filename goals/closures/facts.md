# Facts: Functions in functions, nonlocal, global, and generator values

## Measured

2026-12-21, commit `903184c`, OpenJDK 25.0.5.1, with `_run_program` of
`tests/test_python_idioms.py`.

| Program | Result now |
|---|---|
| A `def` in a `def` | `unsupported statement FunctionDef` |
| `nonlocal n` in a `def` in a `def` | `unsupported statement FunctionDef` |
| `global count`, then `count += 1` | `unsupported statement Global` |
| `k = 1`, `k = 2`, then `lambda a: a * k` | `captured local 'k' is reassigned; only effectively final locals can be captured` |
| `g = (x * 2 for x in items)` | `a generator expression is only supported in join(), sorted(), and list(); use a list comprehension` |
| `e = enumerate(["a", "b"])` | `unsupported builtin enumerate` |

## Current State

- A lambda can capture a local that does not get a new value.
- A generator function at the top level works. Its class is
  `Main$gen$1`.
- A parameter that is a list is an array. The function can change an
  item, but not the length.
- `_local_types` (`Py2APK/compiler_j/infer.py:270`) gives the types of
  the locals of one function. A new parameter needs this type
  (rule 3 of `ast-passes`).

## Open questions for Phase 1

- **The box.** A list of one item, or a small class with one field. Pick
  the one that compiles and gives the same text as CPython.
- **A box for the module.** Can a module have a name that changes? If the
  compiler refuses it, `global` uses a class with one field for each name.
- **The element type of a generator value.** `_local_types` may not give
  the type of `x * 2`. If no type is found, the error asks for an
  annotation, such as `g: Iterator[int] = (...)`.

## Rules from CPython

- A generator value runs its first `for` list at once, and the rest when
  it is read. A call of the new function with that list as an argument
  does the same.
- A function in a function sees the value of `k` at the time of the
  call, not at the time of the `def`. A box gives this. A copy as a
  parameter gives it only when `k` does not change after the `def`.
  So a name that changes after the `def` goes in a box.

## Non-Goals

- A function in a function with a decorator.
- A class in a function.
- `yield` in a lambda.

## Git Pin Points
- goal created: `903184c`
