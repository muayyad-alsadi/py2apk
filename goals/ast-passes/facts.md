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

Additional checks (2026-12-22):
- `print("n", *items)` with an `int` list fails if lowered to `[a, *items]`
  (`cannot add arraylist:I to String[]`). Joining text parts directly
  (`[str(a)] + [str(x) for x in items]`) works for mixed types and any
  number of starred args.
- `(lambda x, y: x + y)(x, y)` fails with `unsupported expression Call`.
  Inlining the lambda body into `[x + y for x, y in zip(a, b)]` works.
- `raise AssertionError([1, 2])` prints `[I@1edf1c96` on the JVM, while
  `assert False, [1, 2]` uses `_TextOf` and prints `[1, 2]`. Using
  `AssertionError(str(m))` preserves Python text formatting.
- `math.inf` and `math.nan` produce invalid Jasmin bytecode today; do not
  add them in this goal.
- `dict((x, x) for x in xs)` and `xs.extend(x for x in ys)` fail today,
  while `{k: v for k, v in ...}` and `xs.extend([...])` compile.

The same day, a processor for `await` was tested by hand. See
[async-suspend facts](../async-suspend/facts.md#the-ast-processor).

## Current State

- `compile_py2j` (`Py2APK/compiler_j/compiler.py:75`) runs
  `tree = rewrite_calls(infer_types(tree))`.
- `infer_types` (`Py2APK/compiler_j/infer.py:1000`) keeps no side table.
  It writes the types into the tree as normal annotations. It also writes
  `$grown[T]` on each list field that grows (`_mark_grown`,
  `infer.py:612`).
- `rewrite_calls` (`Py2APK/compiler_j/comprehensions.py:248`) runs
  `_PythonCalls` (`comprehensions.py:170`), which already visits the
  children first. It rewrites `[*a, x]`, a starred tuple,
  `yield from items` (skipped inside `async def` so `generators.py:926`
  still rejects it), `math.pi`/`math.e`/`math.tau`, `list(x)` and other
  containers, `join(gen)` and `sorted(gen)`, the `asyncio` task calls,
  the JSON calls of a dataclass, and `key=` of builtins.
- `_read_tree` (`Py2APK/compiler_j/indexer.py:112`) runs `infer_types`
  only. No processor of this goal changes a signature, so it stays so.
- `_bind_math_from_import` (`Py2APK/compiler_j/module.py:1079`) already
  handles `from math import <func>` and respects local shadowing.
- `tests/test_pythonic_types.py` currently lists `print(1, *[2, 3])` in
  its `_REJECTED` table.

### Rewrites moving out of the Jasmin writer

Read on 2026-12-22. These six build Python syntax and compile it. None
needs a type:

| Rewrite | Function | Notes |
|---|---|---|
| `match` becomes an `if` chain | moved to `lower_match_statement` (`passes/statements.py`) | Returns `list[stmt]` when subject is not a `Name`. |
| `assert x, m` becomes `if not x: raise AssertionError(str(m))` (or `AssertionError()` when `m is None`) | moved to `lower_assert_statement` (`passes/statements.py`) | Known Jasmin change; runtime output stays identical. |
| `print(*items)` becomes `print(sep.join([str(x) for x in items]))` | `_spread_print`, `places.py:345` | Unified with mixed-arg `print(a, *items, b)`. |
| `a[i] += v` and `a.b.c += v` become `a[i] = a[i] + v` | `_augmented_assign`, `module.py:452` | Returns `list[stmt]` to hold non-`Name` receiver/index. `BinOp.left` uses `ast.Load()`. Skip `ast.Slice`. Keep `Name` handling in `module.py` because `sum()` (`builtins.py:280`) emits `ast.AugAssign`. |
| `del d[k]` becomes `d.pop(k)` | `_delete_statement`, `containers.py:480` | Multi-target `del x, d[k]` returns `list[stmt]` splitting `del x` and `d.pop(k)`. `del name` stays in the writer. Note: `del obj[k]` on a user class with `.pop()` now calls `.pop()`. |
| `divmod(a, b)` becomes `(($h1 := a) // ($h2 := b), $h1 % $h2)` | `_divmod_call`, `builtins.py:217` | Uses `:=` (not hoisting) so `while`, `and`/`or`, `IfExp`, comprehensions, and lambdas keep exact evaluation order. Plain `Name`/`Constant` args need no `:=`. |

These stay in the writer in this goal:
- `_for_unpacked` (`loops.py:239`): handles only nested or starred
  targets (`for a, (b, *c) in rows`), not plain `for a, b in rows`, and
  is also called for writer-generated `_InnerFor` nodes
  (`comprehensions.py:248`, `builtins.py:220`) and `_for_enumerate`
  (`loops.py:204`).
- `zip` (result type), `sum` and `any` over a generator (early exit),
  and `-x` as `x * -1`: deferred to `typed-rewrites`.
- Writer scans that inspect `ast.Delete` or `ast.AugAssign`
  (`collections.py:57`, `hints.py:62`) stay until no such node reaches
  them.

### Walks of the tree now

| Where | Walks |
|---|---|
| `infer_types` | 1, with 2 rounds over the functions, and 2 more over the methods of each class |
| `rewrite_calls` | 1 (replaced by pass 2) |
| Scans of the writer, for each function | `hints.py` (2 rounds, `hints.py:49`), `_classify_lists` (2), `_non_final_names` (1) |
| The writer | 1 |

The only loop "until nothing changes" is `collections.py:798`. It runs
over a list of calls, not over the tree, and it adds to a set that only
grows. So it always ends. The scans of the writer are the goal
`writer-scans`, not this goal.

## The rules

1. **One walk for pass 2.** Pass 1 (`infer_types`), then pass 2 in one
   walk, regardless of processor count. No processor walks the tree
   again, and `lower` does not run a whole-tree `ast.fix_missing_locations`.
2. **Children first.** A processor sees the new form of its children.
3. **Final form (no revisit).** A processor's returned descendants are
   not visited again in pass 2. Every returned node and descendant must
   already be in a form the writer compiles. A test runs pass 2 a second
   time on the result, and the tree does not change (`ast.dump` is
   equal).
4. **Small reads only.** A processor MAY read its own node, the nodes
   under it, and `ctx`. It MUST NOT walk the module.
5. **Repeat only over a list.** A processor MAY repeat work, only over
   items that it already collected, only when each round adds to a set
   that only grows, and only until a round adds nothing.
   `_classify_lists` already works this way.
6. **Types.** A new local needs no annotation: the writer finds the type
   of a local, as now.
7. **Lines.** Each new node gets the line of the node it replaces
   (`ast.copy_location`, with `ast.fix_missing_locations` scoped only to
   the newly built replacement subtree). An error in the new form names
   the user's line and the processor name.
8. **Names.** `ctx.new_name("held")` gives a name with `$`, such as
   `$held1`, reset per `lower()` call. The writer already uses such
   names (`$at`, `$printed`). No user can write one.
9. **Replacement scheduling.** On one node, processors run in
   registration order; later processors see a node returned by an
   earlier one. Returning `list[stmt]` is valid only inside a statement
   list and ends the loop for that node.
10. **One file has the order.** All calls to `register_processor` are in
    `Py2APK/compiler_j/passes/__init__.py`. Duplicate names raise an
    error. Their order there is the order in which they run on one node.
11. **No shared AST nodes.** Copy a node (`copy.deepcopy`) before
    placing it in two positions in the output tree, and set `ast.Load()`
    vs `ast.Store()` contexts accurately.

## Constraints

- A program that compiles now prints the same text after this goal.
- The Jasmin text of each file in `tests/idioms` and of each template is
  the same, after the names of temporaries are made equal. Known
  differences (`assert`, and fewer temps in `a[i] += v` or `divmod`
  where output is identical) must be explicitly allowlisted and
  documented in `evidence.md`.
- Pass 2 compile time on the `kitchensink` template stays under 50 ms
  (median of 10 runs).
- No new dependency. Python's `ast` module has all that is needed.

## Non-Goals

- `ctx.before(stmt)` expression-to-statement hoisting: deferred to
  `async-suspend`, which will add explicit guards against lazy,
  conditional, loop-test, comprehension, and lambda positions.
- `_for_unpacked` (`loops.py:239`): stays in the writer because
  writer-generated `_InnerFor` and `_for_enumerate` depend on it.
- `async with`, `await`, and the other goals in [goal.md](goal.md). Each
  adds the parts of `Ctx` it needs (`ctx.add_top_level`, `ctx.project`,
  etc.).
- `math.inf` and `math.nan` constants: tracked in
  [math-special-floats](../math-special-floats/goal.md).
- The scans of the writer: `writer-scans`.
- `zip`, `sum` and `any` over a generator, and `-x`: `typed-rewrites`.

## Git Pin Points
- goal created: `903184c`
- goal claimed: `1489776`
- goal first verification passed: `ba98199`
- goal last verification passed: `ba98199`
