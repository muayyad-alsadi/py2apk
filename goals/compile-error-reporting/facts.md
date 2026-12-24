# Facts: Report each compile error with its file and line, and compile module-level calls

## Measured

2026-12-25, commit `7931c01`. `compile_project` raises `JasminCompilerError`
to its caller, and does not print it, in two cases:
- `from collections import OrderedDict`:
  `parameter '*args' requires a type annotation`. The error is in the module
  of CPython, not in the code of the user.
- `def f(x: long = 5000000000)`:
  `default for parameter 'x': unsupported default parameter type J`. The
  message has the file and the line.

`P = D.pop("a")` at module level fails with
`unsupported module statement Assign`.

## Constraints

- An error in the index phase and an error in the compile phase use one path
  to the user, with the same form and exit code 1.
- For an import that Py2APK does not support, the error is on the import line
  of the user, and names the module and the name.
- A module-level statement runs one time, in the order of the source, with
  the constants around it. An error there must show its Python message, not
  only `ExceptionInInitializerError`.
- `asyncio.run` at module level is not part of this goal. The goal
  `async-call-forms` has it.
- No new dependency.

## Git Pin Points
- goal created: `7931c01`
