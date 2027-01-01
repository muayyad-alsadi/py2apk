# Plan: Close small syntax, global, lambda, slice, and format chores

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and test scaffolding

- [ ] Claim the goal lock. Run `sila prime` and `sila recall` for Pass 2
      lowering, globals, lambdas, slices, and text formats; record
      queries and match counts.
- [ ] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [ ] Add unit tests in `tests/test_ast_passes.py` for AST-level
      rewrites, shadowing checks (`from asyncio import`, `slice`,
      `map`, `filter`), idempotence, and compile-time rejections
      (wrong tuple arity in `%`, `"%s" % (1, 2)`, unannotated `None`
      global, `slice()` with 0/>3/keyword/starred args, `lambda *args`).
      Keep runtime error checks (`ValueError` on stepped slice mismatch
      or `step == 0`) in JVM-vs-CPython tests, not AST-only tests.
- [ ] Update existing rejection tests that now become valid:
      `tests/test_ast_passes.py:406` (nested def defaults),
      `:415` (`lambda_defaults`), `:433` (`unsupported_global_object`),
      `:440` (`unsupported_global_none` -> keep an unannotated `None`
      reject), `:609` (`star_precision_int`);
      `tests/test_function_defaults.py:255,299`;
      `tests/test_cli_compile_collections.py:382` (stepped slice
      assign). Keep `tests/test_ast_passes.py:447,637` and
      `tests/test_cli_compile_fstring.py:575,702` (`%b` rejection)
      passing.

## Phase 2 — Implementation (add `tests/idioms/pass2_syntax_chores.py` cases with each item)

Because `tests/test_pythonic_types.py` compiles all `tests/idioms/*.py`
files together as one project, append each item's idiom functions to
`tests/idioms/pass2_syntax_chores.py` alongside that item's fix so
partial work never blocks verification.

- [ ] Item 1: Add pre-Pass-1 normalization (next to
      `normalize_signatures` in `Py2APK/compiler_j/call_forms.py`,
      called by both `indexer._read_tree` and `passes.lower`) for
      unshadowed `from asyncio import to_thread, create_task, run,
      ensure_future, gather` (including `as` aliases) and `import
      asyncio as aio` -> `asyncio.<name>`, injecting `import asyncio`
      when needed. Allow those compiler-only names in
      `_bind_module_names` (`Py2APK/compiler_j/module.py:1560`). Verify
      `await to_thread(add, await three(), 1)` through
      `passes/await_suspend.py` and add idiom + `test_async_await.py`
      coverage.
- [ ] Item 2: Split `prepare_globals` (`closures.py:1513`) so cognitive
      complexity stays under 15. Allow `bool`, `long`, `double`,
      `bytes`, `object`, and `dict` on the existing 1-item list path.
      Extend `_constant_annotation_descriptor` (`types.py:511`),
      `_index_module_constants` (`indexer.py:212`),
      `_module_constant` (`module.py:922`), and
      `_collect_module_constant` (`module.py:1047`) for box classes,
      user classes, and `T | None`;
      add a value constructor on global box classes; update
      `lower_global_decl` and `_GlobalRewriter` to emit `$glob.v` for
      boxed globals (`T | None` including `= None`, class objects,
      `list[T]`, `set[T]`). Add idiom tests.
- [ ] Item 3: Implement creation-time value capture for `lambda`
      defaults in `_emit_function_lambda` (`lambdas.py:444`) and
      `_emit_listener` (`lambdas.py:69`), update
      `_require_plain_lambda` (`lambdas.py:516`) and
      `_lambda_has_parameters` (`lambdas.py:817`), scan and rewrite
      defaults in `_scan_expr` (`closures.py:515`) and
      `_ClosureRewriter.rewrite_expr` (`closures.py:973`), lower local
      direct-call defaulted lambdas to local `def`, and support nested
      `def` defaults used as values in `_def_as_value`
      (`closures.py:1173`). Add idiom tests covering
      `[lambda i=i: i for i in range(3)]`, `(lambda x=10: x + 1)()`,
      local multi-arity `f(5)` / `f(5, 2)`, `key=`, `map`, listeners,
      and nested `def` values.
- [ ] Item 4: Lower `dict |= pairs` in Pass 2 by matching
      `ast.AugAssign` with `ast.BitOr` on `dict`-typed targets
      (`is_type_of`) and rewriting `node.value` with `_as_dict`
      (`passes/calls.py:213`), handling list, `zip`, `.items()`,
      generator RHS, and attribute/subscript targets (`c.d |= pairs`)
      while keeping `int |=` and `set |=` untouched. Add idiom tests.
- [ ] Item 5: Implement stepped slice assignment in `_slice_store`
      (`Py2APK/compiler_j/collections.py:240`) + a runtime helper beside
      `list_slice_assign` (`Py2APK/stdlib/py2apk.py:865`), evaluating
      RHS before target and bounds (fixing CPython eval order), copying
      RHS first (`xs[::-1] = xs`, `xs[::2] = xs[::-2]`), rejecting
      `step == 0` with `ValueError`, allowing length change when runtime
      `step == 1`, and raising `ValueError` on length mismatch when
      `step != 1`. Update `lower_del_subscript`
      (`passes/statements.py:137`) + add a stepped slice delete helper
      for `del xs[a:b:s]`. Run `touch Py2APK/stdlib` and add idiom +
      runtime `ValueError` tests.
- [ ] Item 6: Add pre-Pass-1 rewrite (next to `normalize_signatures`)
      converting unshadowed `xs[slice(stop)]`, `xs[slice(start, stop)]`,
      and `xs[slice(start, stop, step)]` to `ast.Slice` (converting
      literal `None` args to omitted bounds; rejecting 0/>3/keyword/
      starred args). Add `is_builtin_call` shadowing checks to
      `is_map_multi` (`passes/sugar.py:56`) and `is_filter_none`
      (`passes/sugar.py:94`). Add idiom tests covering load, store,
      `del`, unannotated returns, class fields, and shadowing.
- [ ] Item 7: Remove the integer precision rejection at
      `passes/text_formats.py:723` and lower `%.*d` (and `%*.3d` across
      `d`/`i`/`u`/`o`/`x`/`X`) via `fmt_int` or `zfill` matching CPython
      negative-precision and `0`-flag rules (`"%08.*d" % (3, 5)` ->
      `'00000005'`). Update `is_percent_format` (`text_formats.py:658`)
      and `_unpack_pct_rhs` (`text_formats.py:954`) so all known-arity
      tuple variables (including `"%d %d" % t`, `"%d %s" % make_pair()`,
      and fixing `"%s" % t` for 1-tuple and 2-tuple) unpack once with
      compile-time arity checks. Add regression idioms for `z`, `n`,
      and literal/dynamic negative `%0*d`. Run `touch Py2APK/stdlib` if
      edited.
- [ ] Register all new Pass 2 processors in
      `Py2APK/compiler_j/passes/__init__.py` in valid order (before
      `closures_nested`, with `function_facts` strictly last).

## Phase 3 — Verification and closure

- [ ] Run `PYTHONHASHSEED=0 just jasmin-diff`, verify only expected
      diffs (zero churn on existing `int`/`str`/`float` globals), and
      delete `.py2apk/jasmin-baseline.json`.
- [ ] Update `docs/ast-passes.md`, `docs/covered.md` (including lines
      485 and 1086), `docs/not-covered.md`, and `ROADMAP.md` (lines
      139-141); run `ripwire . --doc-drift --legend=dict` (zero new
      drift).
- [ ] Run `just check`, `just lint`, targeted `just test` on
      `tests/test_ast_passes.py`, `tests/test_cli_compile_fstring.py`,
      `tests/test_cli_compile_collections.py`,
      `tests/test_cli_compile_lambda.py`,
      `tests/test_function_defaults.py`, `tests/test_async_await.py`,
      `tests/test_writer_scans.py`, `tests/test_pythonic_types.py`, and
      `tests/test_python_idioms.py`, plus
      `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` and standalone `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `feat:`, certify, and
      reconcile `sila goals`.
