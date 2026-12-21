# Facts: `str.format`, `format()`, and more `%` forms, as f-strings

## Measured

2026-12-21, commit `903184c`, OpenJDK 25.0.5.1, with `_run_program` of
`tests/test_python_idioms.py`.

| Program | Result now |
|---|---|
| `"{0:04d} {1}".format(n, "a")` | `unsupported expression Call` |
| `format(3.5, ".2f")` | `unsupported builtin format` |
| `"%(name)s!" % m` | `mapping keys in percent formatting are not supported` |
| `"%*d\|" % (4, 7)` | `'*' width in percent formatting is not supported` |

## Current State

- f-strings compile with the format mini-language, and with a nested
  width and precision (`docs/not-covered.md`, "Text formats").
- `%` with a literal template compiles, without `%(name)s` and `*`.
- `string.Formatter().parse` of CPython reads a `str.format` template.
  The processor runs in CPython, so it can use it.

## Rules from CPython

- `str.format` and an f-string use the same format mini-language. So the
  result is the same.
- Each argument runs one time, from left to right. If the template uses
  an argument two times, or not in order, and the argument is not a name
  or a constant, the processor first saves it with `:=`.
- `%5s` aligns right. `{:5}` aligns a `str` left. So `%*s` needs `>` in
  the f-string.
- The `n` and `z` options are not syntax. They stay unsupported.

## Non-Goals

- A template that is not a literal.
- `str.format_map` and `string.Template`.
- `%r` and `!r` changes. They compile now.

## Git Pin Points
- goal created: `903184c`
