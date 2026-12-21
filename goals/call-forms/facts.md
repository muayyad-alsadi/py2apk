# Facts: `*args`, `**kwargs`, keyword-only parameters, and other defaults

## Measured

2026-12-21, commit `903184c`, OpenJDK 25.0.5.1, with `_run_program` of
`tests/test_python_idioms.py`.

| Program | Result now |
|---|---|
| `def total(*numbers: int)` | `only positional function parameters are supported` |
| `def make(**options: str)` | the same |
| `def move(x: int, *, fast: bool = False)` | the same |
| `def move(x: int, /, y: int)` | the same |
| `def add(a: int, b: int = base())` | `default parameter value must be a literal constant` |
| `def pair(p: tuple[int, int] = (1, 2))` | `unsupported default parameter type [I` |

## Current State

- A call of a project function fills the default values at the call
  site. A keyword argument works, also when it skips a default
  (`docs/covered.md`, "Project call sites fill omitted trailing
  positional arguments").
- `print(*items)` and `[*a, x]` work.
- A parameter that is a list is an array. In Python, `*args` is a tuple,
  which also cannot change. So the array fits.
- `_module_constant_literal` in `Py2APK/compiler_j/indexer.py` accepts
  only a literal as a module constant now.

## Open questions for Phase 1

- **A module value from a call.** `_py2apk_add_b = base()` at the top of
  the module. If the compiler refuses it, keep the error for defaults
  that are not literals, and write the reason in `evidence.md`.
- **The index.** A call in another module must know which parameter is
  `*args` or `**kwargs`. The index must keep this. Find where.

## Rules from CPython

- A default runs one time, when the `def` runs. A mutable default is
  shared by all calls. A module value gives both.
- `*args` takes the extra positional arguments, in order. `**kwargs`
  takes the extra keywords, in order.
- A keyword-only parameter cannot be given by position. Our compiler MAY
  accept more than CPython here, because the program ran on CPython
  first.

## Non-Goals

- `f(*items)` when `f` has no `*args`. More than one number of arguments
  can fit, so the error stays.
- `f(**options)` when `f` has no `**kwargs`.
- `*args` of a Java method. Java varargs are a different form.

## Git Pin Points
- goal created: `903184c`
