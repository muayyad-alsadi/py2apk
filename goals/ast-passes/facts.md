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
  `tree = rewrite_calls(infer_types(tree))`.
- `infer_types` (`Py2APK/compiler_j/infer.py:669`) keeps no side table.
  It writes the types into the tree as normal annotations. It also writes
  `$grown[T]` on each list field that grows (`_mark_grown`,
  `infer.py:612`).
- `rewrite_calls` (`Py2APK/compiler_j/comprehensions.py:248`) runs
  `_PythonCalls` (`comprehensions.py:170`), which already visits the
  children first. It rewrites `[*a, x]`, a starred tuple,
  `yield from items`, `math.pi`, `list(x)` and other containers,
  `join(gen)` and `sorted(gen)`, the `asyncio` task calls, the JSON calls
  of a dataclass, and `key=` of builtins.
- `_read_tree` (`Py2APK/compiler_j/indexer.py:112`) runs `infer_types`
  only. No processor of this goal changes a signature, so it stays so.

### Rewrites inside the Jasmin writer

Read on 2026-12-22. These build Python syntax and compile it. None needs
a type:

| Rewrite | Function |
|---|---|
| `match` becomes an `if` chain | `_match_statement`, `builtins.py:481`, and `_pattern_test` |
| `assert x, m` writes Jasmin directly. It becomes `if not x: raise AssertionError(m)` | `_assert_statement`, `builtins.py:465` |
| `print(*items)` becomes `print(sep.join([str(x) for x in items]))` | `_spread_print`, `places.py:345` |
| `for a, b in rows` becomes `for row in rows: a, b = row` | `_for_unpacked`, `loops.py:239` |
| `a[i] += v` becomes `a[i] = a[i] + v`, with `a` and `i` read one time | `_augmented_assign`, `module.py:452` |
| `del d[k]` becomes `d.pop(k)` | `_delete_statement`, `containers.py:480` |
| `divmod(a, b)` becomes `(a // b, a % b)` | `_divmod_call`, `builtins.py:217` |

These stay in the writer in this goal, because they need a type: `zip`
(the result type), `sum` and `any` over a generator (and an early exit),
and `-x` as `x * -1`. The goal `typed-rewrites` decides where they go.

The writer keeps a value for later with `_hold_value`
(`comprehensions.py:503`). It writes the value to a new local, before the
code that uses it. In pass 2, `ctx.before(stmt)` does the same.

### Walks of the tree now

| Where | Walks |
|---|---|
| `infer_types` | 1, with 2 rounds over the functions, and 2 more over the methods of each class |
| `rewrite_calls` | 1 |
| Scans of the writer, for each function | `hints.py` (2 rounds, `hints.py:49`), `_classify_lists` (2), `_non_final_names` (1) |
| The writer | 1 |

The only loop "until nothing changes" is `collections.py:798`. It runs
over a list of calls, not over the tree, and it adds to a set that only
grows. So it always ends. The scans of the writer are the goal
`writer-scans`, not this goal.

## The rules

1. **Two walks.** Pass 1, then pass 2. No processor walks the tree again.
2. **Children first.** A processor sees the new form of its children.
3. **A processor makes no work at its own node or below.** Else a third
   walk would be needed. A test runs pass 2 again on the result, and the
   tree does not change (`ast.dump` is equal).
4. **Small reads only.** A processor MAY read its own node and the nodes
   under it. It MUST NOT walk the module.
5. **Repeat only over a list.** A processor MAY repeat work, only over
   items that it already collected, only when each round adds to a set
   that only grows, and only until a round adds nothing.
   `_classify_lists` already works this way.
6. **Types.** A new local needs no annotation: the writer finds the type
   of a local, as now.
7. **Lines.** Each new node gets the line of the node it replaces
   (`ast.copy_location`). An error in the new form names the user's line.
8. **Names.** `ctx.new_name("held")` gives a name with `$`, such as
   `$held1`. The writer already uses such names (`$at`, `$printed`). No
   user can write one.
9. **Before the statement.** `ctx.before(stmt)` puts a statement before
   the statement that holds the current node. `async-suspend` needs this
   for `f(await a(), await b())`.
10. **One file has the order.** All calls to `register_processor` are in
    `Py2APK/compiler_j/passes/__init__.py`. Their order there is the
    order in which they run on one node.

## Constraints

- A program that compiles now prints the same text after this goal.
- The Jasmin text of each file in `tests/idioms` and of each template is
  the same, after the names of temporaries are made equal. `assert` is
  the one known change: write it in `evidence.md`.
- The compile time of the `kitchensink` template stays within 5% of now.
- No new dependency. Python's `ast` module has all that is needed.

## Non-Goals

- `async with`, `await`, and the other goals of the list in
  [goal.md](goal.md). Each one adds the parts of the context that it
  needs, such as `ctx.function`, `ctx.add_top_level`, and `ctx.project`.
- The scans of the writer: `writer-scans`.
- `zip`, `sum` and `any` over a generator, and `-x`: `typed-rewrites`.

## Git Pin Points
- goal created: `903184c`
- plan changed to real users: 2026-12-22
