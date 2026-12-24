# Facts: Support module-constant format templates and specs

## Measured

2026-12-24, commit `527b8a4` (after `text-formats` shipped), OpenJDK
25.0.5.1 + CPython:

| Program | Result now |
|---|---|
| `FMT.format(1)` (`FMT = "x={}"` or `FMT: str = "x={}"`) | `unsupported expression Call` / `unknown method signature java/lang/String.format` |
| `MAPF.format_map(m)` | `unsupported expression Call` / `unknown method signature java/lang/String.format_map` |
| `PCT % 3` (plain `%d`) | `percent formatting requires a string literal template` |
| `format(1.5, SPEC)` | `format_spec must be a string literal` |
| `f"{x:{SPEC}}"` | `nested format width requires int` |
| `PCT = "p=%d"; sorted([3, 9], key=lambda PCT: PCT % 4)` | Works today (CPython `[9, 3]`); naive substitution without lambda-param shadow check breaks it silently (`[3, 9]`) |

## Current State

- `text-formats` (Seq #29) is implemented.
- `Ctx` is created in `run_pass2` (`Py2APK/compiler_j/passes/__init__.py:299`),
  not in `infer_types`. Pass 1 already converts `FMT = "..."` to
  `AnnAssign` (`FMT: str = "..."`), and duplicate module constants fail
  as `duplicate module constant`.
- `is_percent_format` (`passes/text_formats.py:544`) skips plain `%d`
  templates, leaving them to `expr.py:947` which requires an inline
  `ast.Constant`. Replacing the constant `Name` with a fresh
  `ast.Constant` in one processor before `format_builtin` handles all
  five forms (`.format`, `.format_map`, plain `%`, extended `%`,
  `format(x, SPEC)`, and `f"{x:{SPEC}}"`).
- `_is_shadowed` (`text_formats.py:182`) checks `ctx.module.body`,
  which would reject every module constant; `_func_binds`
  (`text_formats.py:170`) checks only `func_stack`, missing lambda
  parameters and comprehension targets in `ctx.parents`.
- Local reassignment of a module constant already fails (`module.py:438`).
  A class attribute named `FMT` does not shadow the module constant
  inside a method.

## Constraints

- Collect constants once at the start of `run_pass2` from top-level
  `AnnAssign` `str` literals (reusing `_module_constant_literal`),
  excluding `ctx.global_names`.
- Check shadowing across `func_stack` plus enclosing lambdas and
  comprehensions in `ctx.parents`.
- Create a fresh `ast.Constant` per use with the **use site's** source
  location (Rule 11, no shared AST nodes), so bad-template errors report
  the use line.
- Leave non-constant `t.format(1)` untouched in Pass 2 where existing
  tests expect it, and give a clear error for mutable `global` templates.
- No new dependency.

## Non-Goals

- Imported cross-module constants (`from cfg import FMT` — index stores
  descriptor, not value), class constants (`C.FMT`), function-local
  constants (`t = "x={}"`), and constant `"a" + "b"` module statements
  (rejected as module statements today).
- Runtime dynamic format specs (`dynamic-format-spec` #43 — constant
  specs fold here at compile time; runtime specs stay in #43).
- `TWO % tuple_name` (rejected for literal templates too).

## Git Pin Points
- goal created: `d8979eb`
- goal first verification passed: `8a2b216`
- goal last verification passed: `8a2b216`
