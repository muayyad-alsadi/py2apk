# Facts: Two AST passes, with processors that anyone can add

## Measured

2026-12-21, commit `903184c`, OpenJDK 25.0.5.1. Each program was compiled
and run with `_run_program` of `tests/test_python_idioms.py`.

| Program | Result now |
|---|---|
| `print(1 < x in items)` | `unsupported comparison In` |
| `print(1 < x < 3)` | works |
| `print(0, *items)` | `print() accepts one starred list, and nothing else` |
| `map(add, [1, 2], [3, 4])` | `map() accepts a function and one sequence` |
| `[add(x, y) for x, y in zip(a, b)]` | works |
| `filter(None, [0, 1, 2])` | `filter() needs a function` |
| `from math import pi` | `unsupported import math.pi` |
| `if (n := len(items)) > 2:` | works. A processor can use `:=` |

The same day, a processor for `await` was tested by hand. See
[async-suspend facts](../async-suspend/facts.md#the-ast-processor).

## Current State

- `compile_py2j` (`Py2APK/compiler_j/compiler.py:75`) runs
  `tree = rewrite_calls(infer_types(tree))`. These are two walks of the
  tree, before the Jasmin.
- `infer_types` (`Py2APK/compiler_j/infer.py:669`) keeps no side table.
  It writes the types into the tree as normal annotations: `AnnAssign`
  and the `returns` of a function.
- `rewrite_calls` (`Py2APK/compiler_j/comprehensions.py:248`) runs
  `_PythonCalls`, an `ast.NodeTransformer`. It rewrites `[*a, x]`,
  `join(x for ...)`, `list(x)`, and the JSON calls of a dataclass.
- `_read_tree` (`Py2APK/compiler_j/indexer.py:112`) reads the other
  modules of the project. It runs `infer_types` only, not
  `rewrite_calls`.
- `_local_types` (`Py2APK/compiler_j/infer.py:270`) finds the types of the
  locals of one function. A processor can call it.
- A call site of a project function fills the default values. A keyword
  argument works.

## The rules

1. **Children first.** A processor sees the new form of its children. So
   `async with` is already `try`/`finally` with `await` when the processor
   of the `async def` runs.
2. **A processor makes no work at its own node or below.** Else a third
   pass would be needed. A test runs pass 2 again on the result, and the
   tree does not change (`ast.dump` is equal).
3. **Types.** A new local needs no annotation: the compiler finds the type
   of a local, as now. A new parameter or a new name at the top level gets
   its annotation from the processor.
4. **Small reads only.** A processor MAY read its own node and the nodes
   under it. It MAY call `_local_types` on its own function. It MUST NOT
   walk the module.
5. **Lines.** Each new node gets the line of the node it replaces
   (`ast.copy_location`). An error in the new form names the user's line.
6. **Names.** `ctx.new_name("mgr")` gives a name that the user cannot have
   in the file, such as `_py2apk_mgr_1`.
7. **New top-level code.** `ctx.add_top_level(stmt)` keeps the statement.
   After the walk, it goes at the end of the module. It must already be in
   its final form, because no pass runs on it.
8. **Where am I.** `ctx.function` is the nearest function around the node.
   `ctx.project` is the index of the other modules.
9. **One file has the order.** All calls to `register_processor` are in
   `Py2APK/compiler_j/passes/__init__.py`. Their order there is the order
   in which they run on one node.

## Constraints

- A program that compiles now gives the same Jasmin text after this goal,
  for each file in `tests/idioms` and each template.
- The compile time of the `kitchensink` template stays within 5% of now.
- No new dependency. Python's `ast` module has all that is needed.

## Non-Goals

- `async with`, `await`, and the other goals of the list in
  [goal.md](goal.md).
- The type of any expression. `typed-rewrites` needs it.

## Git Pin Points
- goal created: `903184c`
