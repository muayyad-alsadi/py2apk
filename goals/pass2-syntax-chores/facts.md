# Facts: Close small syntax, global, lambda, slice, and format chores

## Current State (Verified)

- `lower` (`Py2APK/compiler_j/passes/__init__.py:259`) runs
  `normalize_signatures` (`Py2APK/compiler_j/call_forms.py:345`), then
  `infer_types`, then `run_pass2`
  (`Py2APK/compiler_j/passes/__init__.py:234`). `_read_tree`
  (`Py2APK/compiler_j/indexer.py:238`) also calls `normalize_signatures`
  when indexing project files.
- **Item 1 (`from asyncio import`)**: `_bind_module_names`
  (`Py2APK/compiler_j/module.py:1560`) fails first with
  `unsupported import asyncio.to_thread` (same for `create_task`, `run`,
  `ensure_future`, `gather`) because `Py2APK/stdlib/asyncio.py` defines
  `_to_thread`, not those compiler-handled names. Six sites match
  `asyncio.*` text: `is_asyncio_task` (`Py2APK/compiler_j/passes/calls.py:170`),
  `is_asyncio_to_thread` (`Py2APK/compiler_j/passes/calls.py:188`),
  `lower_asyncio_to_thread` (`Py2APK/compiler_j/passes/calls.py:197`,
  which emits bare unimported `_to_thread` on a `Name` call),
  `_lower_call` (`Py2APK/compiler_j/passes/await_suspend.py:618`),
  `Py2APK/compiler_j/async_await.py:760` (`asyncio.gather`),
  `Py2APK/compiler_j/infer.py:488` (`asyncio.run`), and
  `Py2APK/compiler_j/passes/closures.py:171`.
- **Item 2 (mutable module `global`)**: `_ALLOWED_GLOBAL_TYPES`
  (`Py2APK/compiler_j/passes/closures.py:1510`) allows only `int`,
  `str`, and `float`. `prepare_globals`
  (`Py2APK/compiler_j/passes/closures.py:1513`, cognitive complexity 19)
  rejects every `None` initializer before checking annotations.
  `lower_global_decl` (`Py2APK/compiler_j/passes/closures.py:1579`) and
  `_GlobalRewriter` (`Py2APK/compiler_j/passes/closures.py:1614`) store
  globals in a 1-item `list[T]` and rewrite reads/writes to `$glob[0]`.
  One-item lists already compile for `bool`, `long`, `double`, `bytes`,
  `object`, and `dict`. However, `_constant_annotation_descriptor`
  (`Py2APK/compiler_j/types.py:511`), `_index_module_constants`
  (`Py2APK/compiler_j/indexer.py:212`),
  `_module_constant` (`Py2APK/compiler_j/module.py:922`), and
  `_collect_module_constant` (`Py2APK/compiler_j/module.py:1047`) reject
  box classes (`$Box0`), user classes, and `T | None` module statics;
  `_get_or_create_box_class` (`Py2APK/compiler_j/passes/closures.py:857`)
  emits a 0-arg constructor.
- **Item 3 (`lambda` defaults)**: `_scan_expr`
  (`Py2APK/compiler_j/passes/closures.py:515`) rejects `lambda` defaults,
  `_ClosureRewriter.rewrite_expr`
  (`Py2APK/compiler_j/passes/closures.py:973`) rewrites only lambda
  bodies (not defaults), `_def_as_value`
  (`Py2APK/compiler_j/passes/closures.py:1173`) rejects nested `def`
  with defaults used as a value, and
  `_emit_function_lambda` (`Py2APK/compiler_j/lambdas.py:444`),
  `_require_plain_lambda` (`Py2APK/compiler_j/lambdas.py:516`), and
  `_emit_listener` (`Py2APK/compiler_j/lambdas.py:69`) require plain
  positional names.
  Closures capture locals by reference, so binding a temp local in Pass 2
  inside a loop still prints `[2, 2, 2]` instead of `[0, 1, 2]`.
  `eager_call_lambda` (`Py2APK/compiler_j/passes/facts.py:63`) already
  proves creation-time value capture in the writer.
- **Item 4 (`dict |= pairs`)**: `_dict_augmented_assign`
  (`Py2APK/compiler_j/module.py:744`) handles in-place `putAll` and
  property store-back when RHS is a `Map`. `_as_dict`
  (`Py2APK/compiler_j/passes/calls.py:213`) already converts pair
  iterables (`list`, `zip`, `.items()`, 2-tuple generators) into a
  `DictComp`. `is_aug_assign` (`Py2APK/compiler_j/passes/statements.py:278`)
  excludes `BitOr`, and `lower_aug_assign`
  (`Py2APK/compiler_j/passes/statements.py:291`) handles other ops.
- **Item 5 (stepped slice assign and `del`)**: `goals/typed-rewrites/facts.md`
  keeps slice assignment in the writer because it needs `_type_of` and
  growable-list vs array checks. `_slice_store`
  (`Py2APK/compiler_j/collections.py:240`) raises at line 254 on
  `bounds.step is not None`, calls `list_slice_assign`
  (`Py2APK/stdlib/py2apk.py:865`, fixed step 1), and currently evaluates
  target/bounds before RHS (opposite of CPython). `lower_del_subscript`
  (`Py2APK/compiler_j/passes/statements.py:137`) rewrites any slice
  `del` to `target[slice] = []`, which would raise `ValueError` on
  `del xs[::2]` if stepped assignment is enabled without fixing `del`.
  `range_len` (`Py2APK/stdlib/py2apk.py:2419`) already computes stepped
  range lengths.
- **Item 6 (inline `slice(...)` and `sugar.py` shadowing)**: rewriting
  `xs[slice(a, b, c)]` in Pass 2 is too late because Pass 1 infers item
  type `I` instead of `[I` for unannotated returns and class fields; also
  `a[None:2]` does not compile, and CPython rejects keyword arguments on
  `slice()` (`TypeError`).
  `is_map_multi` (`Py2APK/compiler_j/passes/sugar.py:56`) and
  `is_filter_none` (`Py2APK/compiler_j/passes/sugar.py:94`) ignore
  `ctx` and do not call
  `is_builtin_call`.
- **Item 7 (`%` formats and stale docs)**:
  - CPython raises `ValueError` on `"%b" % 5`; `%b` is only valid on
    `bytes %`. Existing tests assert rejection at
    `tests/test_cli_compile_fstring.py:575, 702`.
  - `_parse_format_spec` (`Py2APK/compiler_j/types.py:1076`) and
    `_plan_format_spec` (`Py2APK/compiler_j/types.py:1216`) already
    route both `z` (`coerce_zero`) and `n` (C locale) to `format_value`
    (`Py2APK/stdlib/py2apk.py:3278`). Both literal and dynamic negative
    `%0*d` widths already work in `Py2APK/compiler_j/passes/text_formats.py`.
    `docs/not-covered.md`, `docs/covered.md`, and `ROADMAP.md` still
    carry stale claims saying they fail.
  - `_parse_percent_spec` (`Py2APK/compiler_j/types.py:1303`) parses
    `%.*d`, but `text_formats.py:723` rejects integer precision;
    `fmt_int` (`Py2APK/stdlib/py2apk.py:2710`) already accepts precision.
    Measured CPython rules: negative precision pads nothing; sign goes
    before zero-pad (`"%8.*d" % (3, -5)` -> `'    -005'`); `0` flag
    still applies with precision (`"%08.*d" % (3, 5)` -> `'00000005'`).
  - `is_percent_format` (`Py2APK/compiler_j/passes/text_formats.py:658`)
    returns `False` for `"%d %d" % tuple_var` (no `%s`/`%r`/`*`/mapping),
    falling through to `_percent_operands` (`Py2APK/compiler_j/expr.py:1104`).
    `_unpack_pct_rhs` (`Py2APK/compiler_j/passes/text_formats.py:954`)
    accepts only tuple literals, and `"%s" % t` silently prints `'(1,)'`
    instead of `'1'` for a 1-tuple and prints `'(1, 2)'` instead of
    raising an arity error for a 2-tuple.
- **Test runner fact**: `tests/test_pythonic_types.py` runs
  `tests/idioms/*.py` against CPython (compiling all idiom files as one
  project); `tests/test_python_idioms.py` does not scan `tests/idioms/`.

## Design & Constraints

- Follow all eleven rules of `docs/ast-passes.md` for Pass 2 processors:
  one Pass 2 walk, children-first, idempotent output, no shared AST
  nodes, fresh `$` names from `ctx.new_name`, source locations copied,
  and `function_facts` registered last.
- **Item 1**: Run import/alias normalization for unshadowed
  `from asyncio import to_thread, create_task, run, ensure_future, gather`
  (and `as` aliases) and `import asyncio as aio` before Pass 1 (next to
  `normalize_signatures`, called by both `indexer._read_tree` and
  `passes.lower`), injecting `import asyncio` when needed and skipping
  compiler-only `asyncio` names in `_bind_module_names`. Check module
  and local shadowing so user names are never rewritten.
- **Item 2**: Split `prepare_globals` so cognitive complexity stays
  under 15. Keep 1-item lists for `int`, `str`, `float`, `bool`, `long`,
  `double`, `bytes`, `object`, and `dict` (zero Jasmin churn on shipped
  idioms). Extend `_constant_annotation_descriptor`,
  `_index_module_constants`, `_module_constant`, and
  `_collect_module_constant` for box classes, user classes, and
  `T | None`; add a value constructor on global box classes; tag each
  global in `ctx` so `_GlobalRewriter` emits `$glob.v` for boxed globals
  (`T | None`, class objects, `list[T]`, `set[T]`) and `$glob[0]` for
  list-backed globals. Keep a clear error for unannotated `x = None`.
- **Item 3**: Evaluate `lambda` default expressions at lambda creation
  time (left-to-right) and capture them by VALUE in `_emit_function_lambda`
  and `_emit_listener` (following `eager_call_lambda`), using the
  expected `Callable` / SAM arity to supply omitted trailing defaults.
  Lower direct-call local defaulted lambdas (`f = lambda x, y=1: ...`)
  to a local `def` so `call_forms` handles multi-arity calls. Scan and
  rewrite default expressions in `_scan_expr` and `_ClosureRewriter`.
  Apply the same creation-time default rule to nested `def` values in
  `_def_as_value`.
- **Item 4**: Match `ast.AugAssign` with `ast.BitOr` when target is
  `dict`-typed (`is_type_of`), rewrite only `node.value` with
  `_as_dict(node.value, ctx)` (including generator RHS and
  attribute/subscript targets like `c.d |= pairs`), and let
  `_dict_augmented_assign` perform in-place `putAll`. Never match
  `int |=` or `set |=`.
- **Item 5**: Implement stepped slice assignment in `_slice_store` + a
  runtime helper beside `list_slice_assign`. Evaluate RHS BEFORE target
  and bounds (fixing CPython eval order for all slice assignments).
  Snapshot/copy RHS (`list(rhs)`) before mutating so `xs[::-1] = xs` and
  `xs[::2] = xs[::-2]` work. Reject `step == 0` with `ValueError`; allow
  length changes when runtime `step == 1`; raise `ValueError` on length
  mismatch when `step != 1`. Update `lower_del_subscript` to call a
  stepped slice delete helper (no length check, reject `step == 0`).
- **Item 6**: Rewrite unshadowed `xs[slice(stop)]`,
  `xs[slice(start, stop)]`, and `xs[slice(start, stop, step)]` to
  `ast.Slice` before Pass 1 (next to `normalize_signatures`) using a
  standalone scope check. Convert literal `None` arguments to omitted
  `None` slice bounds. Reject 0 args, >3 args, keyword args, and
  starred args. Add `is_builtin_call` checks to `is_map_multi` and
  `is_filter_none` in `sugar.py`.
- **Item 7**: Keep `"%b"` rejected. Route all known-arity tuple RHS
  expressions (including `"%d %d" % t` and `"%s" % t`) through
  `lower_percent_format` with single RHS evaluation via `NamedExpr` and
  compile-time arity check. Lower `%.*d` (and `%*.3d` across
  `d`/`i`/`u`/`o`/`x`/`X`) via `fmt_int` or `zfill` matching CPython
  negative-precision and `0`-flag rules.
- If `Py2APK/stdlib/py2apk.py` changes, run `touch Py2APK/stdlib`.
- No new dependencies.

## Out of Scope (Assigned to Explicit Goals)

Every item removed from or excluded from this goal lands on a concrete
goal package (no silent deferrals):

- **`bytes % values` (including `b"%b"`)** ->
  [`goals/bytes-percent-format/goal.md`](../bytes-percent-format/goal.md)
  (#51). Hard prerequisite: separate bytes formatting pipeline and
  byte-buffer helpers (>2x test floor).
- **Runtime `slice` objects (`s = slice(1, 5)`) and tuple subscript
  (`a[1, 2]`)** ->
  [`goals/slice-objects/goal.md`](../slice-objects/goal.md) (#52).
  Pre-documented in `docs/not-covered.md:126`; requires a new runtime
  `py2apk/Slice` type across `types.py`, `infer.py`, `collections.py`,
  and `py2apk.py` (>2x test floor).
- **Optional runtime `None` slice bounds (`a[:n]` where `n: int | None`
  is `None` at runtime)** ->
  [`goals/optional-slice-bounds/goal.md`](../optional-slice-bounds/goal.md)
  (#53). Separate runtime-bound bug discovered during plan review.
- **Cross-module mutable `global` (`from other import count`)** ->
  [`goals/cross-module-globals/goal.md`](../cross-module-globals/goal.md)
  (#54). Pre-documented in `docs/not-covered.md:91` and
  `goals/closures/facts.md`; requires cross-file mutable box export
  across `indexer.py`, Pass 1, Pass 2, and `module.py` (>2x test floor).
- **`lambda *args`/`**kwargs`, keyword calls of function values, and
  escaping multi-arity `Callable` defaults** ->
  [`goals/callable-signatures/goal.md`](../callable-signatures/goal.md)
  (#55). Pre-documented in `docs/not-covered.md:89,121`; requires
  `py2apk$fn$` call-ABI / varargs / keyword-dispatch redesign (>2x test
  floor).
- **Runtime non-literal templates (`local_tmpl.format(...)`,
  `local_tmpl % x`), `*args`/`**kwargs` in `str.format`, and
  variable-length tuple `%` args** ->
  [`goals/runtime-format-templates/goal.md`](../runtime-format-templates/goal.md)
  (#56). Pre-documented in `docs/not-covered.md:142` and
  `ROADMAP.md:139`; requires a runtime template parser in
  `Py2APK/stdlib/py2apk.py` (>2x test floor).
- **Unannotated empty dict merge (`a = {}; a |= {...}`) and custom
  `__or__`/`__ior__` on user classes** ->
  [`goals/dict-operator-protocol/goal.md`](../dict-operator-protocol/goal.md)
  (#57). Pre-documented in `docs/not-covered.md:385`; requires
  alias-safe empty-dict retyping and dunder operator dispatch.

## Git Pin Points
- goal claimed: `9c1573c`
- goal first verification passed: `92e98b3`
- goal last verification passed: `92e98b3`
