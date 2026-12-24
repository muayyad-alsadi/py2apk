# Facts: `*args`, `**kwargs`, keyword-only parameters, and constant defaults

## Measured

2026-12-24, commit `c164c0c`, OpenJDK 25.0.5.1, with `_run_program` of
`tests/test_python_idioms.py` (60+ JVM probes against CPython).

| Program | Result now |
|---|---|
| `def total(*numbers: int)` | `only positional function parameters are supported` |
| `def make(**options: str)` | `only positional function parameters are supported` |
| `def move(x: int, *, fast: bool = False)` | `only positional function parameters are supported` |
| `def move(x: int, /, y: int)` | `only positional function parameters are supported` |
| `def add(a: int, b: int = LIMIT)` or `60 * 60` | `default parameter value must be a literal constant` |
| `def pair(p: tuple[int, int] = (1, 2))` | `unsupported default parameter type [I` |
| `f(b=s(1), a=s(2))` | **Silent wrong output:** JVM runs `s(2)` before `s(1)` |
| `f(())` with `tuple[int, ...]` param | Compile error on empty tuple |
| Host stdlib modules with `*args` (34 tested) | Every one also has unannotated params, so `*args` alone does not unlock them |

## Current State

- `_read_tree` (`Py2APK/compiler_j/indexer.py:112`) runs `infer_types`
  only. Running full `lower()` there creates a cycle with `project`,
  changes ~20 stdlib types, doubles indexing time (0.77 s -> 1.45 s),
  and leaks internal `$glob_*` names into the index.
- `_MethodSignature` (`Py2APK/compiler_j/types.py:33`) holds
  `parameters`, names, and `parameter_defaults`:
  - `_parameter_default_map` (`Py2APK/compiler_j/types.py:217`)
  - `_module_constant_literal` (`Py2APK/compiler_j/types.py:278`, not
    `indexer.py`)
- `_positional_compatible`, `_select_keywords`, and `_order_arguments`
  in `Py2APK/compiler_j/calls.py:197` already bind arguments and fill
  defaults for functions, methods, constructors, and inherited methods.
- `_parameters` (`infer.py:484`) and `_local_types` (`infer.py:566`)
  only read `posonlyargs + args`, missing `kwonlyargs`, `vararg`, and
  `kwarg`.
- `tests/test_function_defaults.py:274` asserts the old rejection
  messages for `kwonly`, `posonly`, `vararg`, and `kwarg`.
- `_run_program` compiles a single `Main.py` file; cross-module tests
  belong in `tests/test_function_defaults.py` (`_compile_multi`).

## Resolved Design Decisions

1. **No full `lower()` in `_read_tree`:** Add a small signature
   normalizer called before `infer_types` in both `_read_tree` and
   `lower`, and teach `infer.py` (`_parameters`, `_local_types`) to read
   `kwonlyargs`, `vararg`, and `kwarg`.
2. **Pack in `calls.py` binder, not Pass 2:** Record vararg, kwarg,
   positional-only count, and name-keyed defaults on `_MethodSignature` in
   `types.py`. Packing in `calls.py` handles `obj.m(...)`, `Cls(...)`,
   inherited methods, and forward/recursive calls cleanly without
   needing receiver types in Pass 2.
3. **`*args` as `tuple[T, ...]`:** Fix empty `()` tuple passing for
   `total()`. Note in `docs/covered.md` if `print(args)` differs from
   CPython `(1, 2)` vs `[1, 2]`.
4. **Always copy on `f(*items)` / `f(**options)`:** Build a fresh
   sequence/dict (`[*items]`, `{**options}`) so mutating `kwargs` inside
   the callee cannot mutate the caller's dict.
5. **Defaults by name:** Store defaults keyed by parameter name so
   `def f(a: int = 1, *, b: int)` works without reordering parameters.
   Constant-fold `LIMIT`, `60 * 60`, and tuple literals in the index.
6. **Keyword evaluation order:** Evaluate call arguments left-to-right
   into temporaries in source order before reordering for the JVM call.
7. **Non-literal module values and call defaults (`<clinit>`):** Emit
   non-literal module-level initializers (e.g. `b: int = base()`) and
   non-literal parameter defaults once in `<clinit>` in source order,
   keeping existing literal constants unchanged.
8. **Incremental caller invalidation:** `_modified_sources`
   (`Py2APK/cli_compile.py`) currently recompiles only files whose own
   mtime changed, leaving callers stale when a callee signature or
   default changes. Track module interface signatures (or reverse
   imports) so dependent callers recompile when a callee signature or
   default changes, without slowing clean incremental builds.

## Non-Goals

- `f(*items)` into a fixed-arity function with omitted required params,
  and `f(**options)` into a function without `**kwargs`.
- Java varargs and `*args`/`**kwargs` on builtins (other than `print`).
- `lambda` with `*args`, `**kwargs`, or defaults (tracked separately).

## Git Pin Points
- goal created: `903184c`
- goal first verification passed: `8a2b216`
- goal last verification passed: `8a2b216`
