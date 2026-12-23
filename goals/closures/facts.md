# Facts: Functions in functions, nonlocal, global, and generator values

## Measured

2026-12-23, commit `ae972e3`, OpenJDK 25.0.5.1, with `_run_program` of
`tests/test_python_idioms.py`.

| Program | Result now |
|---|---|
| A `def` in a `def` | `unsupported statement FunctionDef` |
| `nonlocal n` in a `def` in a `def` | `unsupported statement FunctionDef` |
| `global count`, then `count += 1` | `unsupported statement Global` |
| `k = 1`, `k = 2`, then `lambda a: a * k` | `captured local 'k' is reassigned; only effectively final locals can be captured` |
| `g = (x * 2 for x in items)` or `for y in (x * 2 for x in items):` | `a generator expression is only supported in join(), sorted(), and list(); use a list comprehension` |
| `e = enumerate(["a", "b"])` | `unsupported builtin enumerate` |
| 1-item list box `[0]` captured by lambda and passed to `list[int]` param | **Silent wrong output:** `ArrayList` copied to `int[]` on call (CPython `2 3`, JVM `0 1`) |
| Single-field box class (`int`, `str \| None`, `list[int]`, `b.v.append(2)`) | Works and matches CPython |
| Module-level 1-item list read/written directly (`int`, `str`, `float`) | Works and matches CPython (module objects and annotated `[None]` do not compile) |

## Current State

- Prerequisites `ast-passes`, `typed-rewrites`, and `writer-scans` are
  all implemented. `get_function_facts` (`Py2APK/compiler_j/passes/facts.py:37`)
  raises `RuntimeError` if any function lacks facts, so every function
  added at top level MUST have `collect_function_facts` run on it.
- `_local_types` (`Py2APK/compiler_j/infer.py:281`) currently types only
  parameters and plain `Name` `Assign`/`AnnAssign`. It misses `for`
  targets, `with` targets, tuple unpacking, `p[0]`, comprehensions,
  `max(p)`, `sorted(p)`, `d.get()`, and `self` in methods.
- `infer_types` runs before Pass 2 (`passes/__init__.py:217`) and inspects
  only top-level functions and methods; an unannotated inner function
  gets no return type unless inferred during hoisting.
- Module constants are `public static final` (`module.py:739,865`);
  reassigning a module constant fails (`duplicate module constant`).
- Existing fused consumers (`passes/calls.py:143,259`, `builtins.py:209`,
  `comprehensions.py:61`) inspect child `GeneratorExp` and `enumerate`
  nodes, so Pass 2 must NOT hijack them during children-first traversal.
- Existing refusal tests that assert the old lambda-reassignment error
  must be updated: `tests/test_python_idioms.py:631`,
  `tests/test_cli_compile_lambda.py:463`, and
  `tests/test_writer_scans.py:28`.
- The project index does not need hoisted synthetic functions/classes:
  functions, generators, and box classes added in Pass 2 compile and run.

## Resolved Design Decisions

1. **The box (resolved):** Do NOT use a 1-item list (it silently loses
   writes when passed to a `list[T]` parameter). Generate a small box
   class with one typed field per type (`Generic[T]` does not compile).
   Also box captured lists that the inner function mutates (`append`) or
   passes on.
2. **A box for the module (resolved):** Collect `global` names in Pass 1
   (`infer_types`, which already walks the module) so Pass 2 stays one
   walk and can rewrite readers in earlier functions that have no
   `global` statement. Store each mutable global in a 1-item module list
   (works for `int`, `str`, `float`; raise a clear error for unsupported
   object / `[None]` module globals and cross-module mutable globals).
3. **Element type of a generator value:** Use `_local_types` (extended
   in Phase 1) and target annotation when present; if still unknown,
   emit a clear error asking for `g: Iterator[T] = (...)` with
   `from collections.abc import Iterator` (`typing.Iterator` is rejected).

## Rules from CPython and `ast-passes`

- A generator value evaluates its first `for` iterable eagerly and the
  rest lazily; multiple `for` clauses and `if` filters are supported.
- A closure sees the value of a captured name at call time, not `def`
  time (including loop variables and names assigned once after `def`).
- Allocate a loop's box once before the loop, not on each pass.
- Rewrite `AugAssign` on a boxed name directly (`$box.v = $box.v + 1`,
  no Pass 2 revisit), and lower non-attribute targets (`for`, tuple
  unpack, `with ... as`, `except ... as`, `del`) via a `$held` temp.
- Propagate captures to a fixed point for self-recursive and
  sibling-calling inner functions.
- Rename `self` when hoisting a nested `def` out of a class method (a
  top-level parameter named `self` fails).
- Use `$` names from `ctx.new_name` (Rule 8), never user-writable prefixes.

## Non-Goals

- Decorators on inner functions, local classes, and `yield` in a lambda.
- Default arguments on inner functions used as values or `lambda i=i: ...`
  (belongs to [call-forms](../call-forms/goal.md); reject with a clear
  error).
- Cross-module mutable `global` (`from other import count`; reject with
  a clear error).
- Fixing the general `ArrayList`-to-array parameter copy bug outside
  closures: tracked in [list-param-alias](../list-param-alias/goal.md)
  (document it in `docs/not-covered.md` during this goal).

## Git Pin Points
- goal created: `903184c`
- goal first verification passed: `fb9dc00`
- goal last verification passed: `fb9dc00`
