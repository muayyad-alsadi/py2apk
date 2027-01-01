# Two AST Passes

The Jasmin compiler lowers a Python file in two AST passes before the
Jasmin writer runs.

| Pass | Function | What it does |
|---|---|---|
| 1 | `infer_types` | Infers types, writes annotations into the tree, and collects module `global` names (`get_global_names`). |
| 2 | `run_pass2` | Runs one children-first walk over the tree, applies registered processors, and appends queued top-level items. |

`lower` in `Py2APK/compiler_j/passes/__init__.py` runs
`normalize_signatures` (`Py2APK/compiler_j/call_forms.py`), Pass 1,
and then Pass 2. `compile_py2j` calls `lower`. `_read_tree` in the
indexer also calls `normalize_signatures` before `infer_types`.
`normalize_signatures` also canonicalizes unshadowed `from asyncio import` /
`import asyncio as` calls and rewrites unshadowed inline `xs[slice(...)]`
subscripts to `ast.Slice` before Pass 1 so type inference sees them.
`Ctx`, `Processor`, and `register_processor` live in the leaf module
`Py2APK/compiler_j/passes/registry.py` and are re-exported from
`Py2APK/compiler_j/passes/__init__.py`.

A processor for a builtin such as `print` must first ask if the program
gave that name a new meaning. `is_builtin_call(node, ctx, "print")` in
`Py2APK/compiler_j/passes/scope.py` answers this. Do not write a new
scope check in a processor.

These modules hold the rules that more than one part of the compiler
needs. Add a new rule there, and not in the module that uses it.

| Module | Question | Main interface |
| :--- | :--- | :--- |
| `scopes.py` | Which names does this function own? | `scope_names`, `function_names`, `own_nodes` |
| `list_changes.py` | Does this syntax change or fill a list? | `changed_lists`, `added_items` |
| `local_lists.py` | Which local lists must grow? | `LocalLists`, `tuple_locals` |
| `methods.py` | What does this builtin or method return? | `BUILTIN_RESULTS`, `method_result` |

All of them are in `Py2APK/compiler_j`. `tests/test_scopes.py` compares
`scopes.py` with the `symtable` module of Python. Pass 1 and the Jasmin
writer both read the method tables in `methods.py`. When you add a method
there, a function that returns it needs no return annotation.

## How a processor works

Register a processor with `register_processor`:

```python
register_processor("chained_in", is_chained_in, lower_chained_in)
```

- `name`: a unique name. It appears in error messages and in tests.
  Duplicate names raise `ValueError`.
- `is_applicable(node, ctx) -> bool`: a fast check on one node and the
  current traversal context.
- `process(node, ctx) -> ast.AST | list[ast.stmt]`: returns the lowered
  node, or a list of statements when inside a statement list.

`Ctx` gives a processor these tools:

- `ctx.new_name(prefix)`: returns a fresh synthetic name with `$`
  (for example `$held1`), reset on each `lower` call.
- `ctx.in_async_function`: `True` inside an `async def`, `False` inside
  a plain `def` or at module level.
- `ctx.enclosing_class`, `ctx.func_stack`, `ctx.enclosing_function`, and
  `ctx.parent` / `ctx.parents`: enclosing class, function stack, and
  `(parent_node, field_name)` traversal context.
- `ctx.add_top_level(stmt)` and `ctx.ensure_import(module, name)`: queue
  hoisted functions, box classes, and imports to be added to the module
  after the walk; every added top-level function and class method has
  `collect_function_facts` run on it.
- `ctx.box_classes`, `ctx.global_names`, `ctx.global_boxes`, and
  `ctx.str_constants`: shared box-class cache (one single-field box class
  per type), module-level mutable global table populated from Pass 1, and
  immutable module-level string constants populated once in `run_pass2`
  for `const_template` (registered before `format_builtin`).
- `ctx.error(node, msg)`: raises `JasminCompilerError` with the source
  path, user line number, and processor name.

Tests can disable one processor with `processor_off(name)` or with
`lower(tree, disabled=(name,))`.

## The eleven rules

1. **One walk for Pass 2.** Pass 2 walks the tree one time, regardless
   of how many processors are registered. No processor walks the whole
   module again; a function-level processor such as `function_facts` may
   walk its own function subtree after all child rewrites have run.
2. **Children first.** Every child is lowered before its parent is
   visited.
3. **Final form (no revisit).** Returned descendants are not visited
   again in Pass 2. Every returned subtree must already compile in the
   Jasmin writer. Running `run_pass2` a second time must not change the
   tree.
4. **Small reads only.** A processor may read its own node, its
   descendants, and `ctx`. It must not walk the module.
5. **Repeat only over a list.** A processor may repeat work only over
   items it already collected, only when each round adds to a set that
   only grows, and only until a round adds nothing.
6. **Types.** A new local does not need an annotation; the Jasmin
   writer infers local types.
7. **Lines.** Each new node gets the source location of the node it
   replaces (`ast.copy_location`, with `ast.fix_missing_locations`
   scoped only to the new subtree).
8. **Names.** Use `ctx.new_name(...)` for temporary names. No user can
   write a name with `$`.
9. **Replacement scheduling.** On one node, processors run in
   registration order. Later processors see a node returned by an
   earlier one. Returning `list[stmt]` is valid only in a statement
   list and ends the loop for that node.
10. **One file has the order.** All `register_processor` calls live in
    `Py2APK/compiler_j/passes/__init__.py`. Their order there is the
    execution order on one node.
11. **No shared AST nodes.** Copy a node (`copy.deepcopy`) before
    placing it in two positions, and set `ast.Load()` and `ast.Store()`
    contexts accurately.

## Function facts (`function_facts`)

`function_facts` (`Py2APK/compiler_j/passes/facts.py`) is registered
**last** in `Py2APK/compiler_j/passes/__init__.py`. Because Pass 2
visits children first, every rewrite inside a function body has already
completed when `collect_function_facts` runs on `ast.FunctionDef` or
`ast.AsyncFunctionDef`.

`collect_function_facts` attaches a frozen `FunctionFacts` dataclass to
the function node (read via `get_function_facts`) and marks inline
`self.x = [...]` list literals directly on the `ast.List` node (read via
`is_field_list`). These attributes stay off the AST fields so
`ast.unparse` output is unchanged.

Attached facts:

- `non_final`: locals reassigned, mutated in a loop, or reassigned from
  a parameter (must not be captured by a nested lambda).
- `is_async`: `True` for `ast.AsyncFunctionDef`, `False` for
  `ast.FunctionDef`.
- `lists`: a `LocalLists` with the aliases, literals, changes, and calls
  of the local lists. `_classify_lists` calls its `growing` method. The
  writer only tells it which calls take a Java array.
- `unclear_names`: locals assigned `None`, an empty container, or
  multiple values, read by `_hint_locals`.
- `maybe_unassigned`: sorted `(name, lineno)` pairs for conditionally born
  locals that may be read before assignment (used to emit compile-time
  warnings).
- `param_passes`: the calls that get a parameter as an argument. The
  writer reads it to reject a Java array when the called function changes
  that list.

`passes/calls.py` also holds `iter_builtin` (lowering `iter(x)` and
`iter(callable, sentinel)`), `pow_call` (`pow(a, b)` to `a ** b`),
`empty_test` (`x in {}` and `len({})` to a constant), `from_keys`
(`dict.fromkeys` to a dict comprehension), `many_loops` (`d.update(b=2)`
and `s.union(a, b)` to calls with one argument), and `dict_ior_pairs`
(`d |= pairs` for iterable-of-pairs RHS). `passes/closures.py` holds
`local_defaulted_lambda` (lowering direct-call local defaulted lambdas to
local `def` before `closures_nested`). `passes/statements.py` holds
`chained_assign` (lowering non-constant `a = b = v` inside functions before
`closures_nested` and `function_facts`).

Typed decisions (`_accepts_list_array` overload checks and `_walk_types`
type inference) remain in the Jasmin writer, which stores per-body typed
results in `_BodyScanState`.

`statements.py` also holds the `async_with` processor. It lowers each
`async with` item to `try`/`except`/`finally` with `await`, and passes the
exit truth test and first exit argument through the `_ExitTrue` and
`_ExcArg` writer intrinsics.

`await_suspend.py` holds the `await_suspend` processor (registered after
`async_with` and `chained_assign`, and before `closures_nested`). It lifts
each `await` inside an `async def` into statement position as a `_Suspend`
node while preserving left-to-right order, short-circuiting, and
`while ... else` semantics, leaving typed dispatch to the Jasmin writer.
A value to the left of an `await` is saved in a new local only when the wait
can change it. `super()`, a lambda, and an empty list or dict stay in place,
because in a local they lose their type. The names of a comprehension that
becomes a loop get new private names. `and` and `or` in a test become
branches, so their two sides can have different types.

`facts.py` holds `eager_call_lambda`, for `asyncio.to_thread(f, x)`. The
writer saves `f` and `x` in locals before it makes this lambda, so the names
in it are not captures.

`text_formats.py` holds `format_builtin`, `str_format`, `str_format_map`,
and `percent_format`. Each lowers literal templates (and literal
`format()` specs) to f-strings before `closures_nested` and
`function_facts`, using left-to-right tuple pre-evaluation holds when
arguments are repeated, out of order, or unused.

## Adding a processor

1. Put the predicate and lowering function in the right module under
   `Py2APK/compiler_j/passes/` (`calls.py`, `closures.py`, `facts.py`,
   `statements.py`, `sugar.py`, or `text_formats.py`), importing `Ctx`
   from `Py2APK.compiler_j.passes.registry` under `if TYPE_CHECKING:`.
2. Register the processor in `Py2APK/compiler_j/passes/__init__.py` in
   the exact order it should run relative to other processors (always
   before `function_facts`, which must remain last).
3. Add positive, negative, and idempotence tests in
   `tests/test_ast_passes.py`, and add a JVM-vs-CPython idiom in
   `tests/idioms/`.
