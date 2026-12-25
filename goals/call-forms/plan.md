# Plan: `*args`, `**kwargs`, keyword-only parameters, and constant defaults

Read [facts.md](facts.md) first. Prerequisites `ast-passes` and
`closures` are already complete. Commit each logical step separately.

## Phase 1 — Baseline and tests

- [x] Run `sila prime` and record the time. Run `sila recall` for
      `varargs`, `kwargs`, `default parameter`, and `indexer`. Record
      each query and its match count. Run `ripwire . --impact=` for
      `_index_source`, `_module_constant_literal`,
      `_parameter_default_map`, `_parameters`, `_order_arguments`,
      `_parameter_signature`, and `_modified_sources`.
- [x] Run `just jasmin-snapshot` before any code edit so Phase 3 can
      verify zero unintended diffs with `just jasmin-diff` (allowlisting
      only the keyword evaluation-order fix).
- [x] Add `tests/idioms/call_forms.py` covering: `*args` (including
      empty `total()`, `len`, indexing, iteration, `sum`, forwarding
      `wrapper(*args, **kwargs)`), `**kwargs` (call-order iteration,
      dict isolation on `f(**d)`), `def f(a=1, *, b)`, `def f(a, /, **kw)`
      called as `f(1, a=2)`, mixed `f(1, *xs, *ys, x=2, **d)`, methods /
      `__init__` / `@staticmethod` / `async def` / generators / nested
      `def`, `async def __aexit__(self, *args: object)`, `LIMIT` /
      `60 * 60` / `(1, 2)` / `base()` defaults, non-literal module-level
      values (`b: int = base()`), and `f(b=s(1), a=s(2))` evaluation
      order.
- [x] Add cross-module tests (both file orders) and rejection table in
      `tests/test_function_defaults.py` (updating lines 274–277):
      unannotated `*args`/`**kwargs`, unknown/duplicate keyword, missing
      required kwonly, keyword for posonly, calling `*args` through a
      function value, `f(*items)` on fixed-arity, `f(**d)` without
      `**kwargs`, and Java varargs.
- [x] Add a multi-module incremental compile test in
      `tests/test_cli_compile_command.py` where module B's default value or
      `*args` signature changes and module A is recompiled automatically.

## Phase 2 — Implementation (in order)

- [x] **Step 1 (Signature normalization & Pass 1):** Add a lightweight
      signature normalizer called before `infer_types` in `_read_tree`
      and `lower` (do NOT run full `lower` in `_read_tree`). Teach
      `_parameters` (`infer.py:484`) and `_local_types` (`infer.py:566`)
      to bind `kwonlyargs`, `vararg`, and `kwarg`.
- [x] **Step 2 (Metadata & name-keyed defaults):** Extend
      `_MethodSignature` (`types.py:59`) with `vararg`, `kwarg`,
      `posonly_count`, and name-keyed defaults (handling `def f(a=1, *, b)`
      across functions, methods, and constructors).
- [x] **Step 3 (Keyword evaluation order — standalone `fix:` commit):**
      Hold call arguments in source left-to-right order in `calls.py`
      before reordering for the JVM call, fixing `f(b=s(1), a=s(2))`.
- [x] **Step 4 (`*args` packing & empty `()`):** Pack extra positional
      args and `f(1, *xs, *ys)` into a fresh `tuple[T, ...]` in
      `calls.py`; fix passing `()` to a `tuple[T, ...]` parameter.
- [x] **Step 5 (`**kwargs` packing):** Pack extra keywords and
      `f(**d, k=1)` into a fresh `LinkedHashMap` preserving call order
      (copying `d` so caller's dict is never mutated). Handle `posonly`
      + `**kwargs` name clash (`f(1, a=2)`).
- [x] **Step 6 (Constant & tuple defaults):** Fold module constant
      names (`LIMIT`), constant expressions (`60 * 60`), and literal
      tuples `(1, 2)` in `_parameter_default_map` / index.
- [x] **Step 7 (Non-literal module values & call defaults in `<clinit>`):**
      Emit non-literal module-level initializers (`b: int = base()`) and
      non-literal parameter defaults once in `<clinit>` in source order
      in `module.py`, `types.py`, and `calls.py`.
- [x] **Step 8 (Incremental caller invalidation):** Update
      `Py2APK/cli_compile.py` (`_modified_sources`) to track module
      signatures/defaults (or reverse imports) and schedule dependent
      callers for recompilation when a callee signature or default
      changes, keeping clean builds fast.
- [x] Verify joint tests with `closures` (nested `def` with `*args` and
      kwonly, `tests/test_ast_passes.py` idempotence and order tests).

## Phase 3 — Verification

- [x] Run `just jasmin-diff` (allowlisting only the evaluation-order
      fix).
- [x] Update `docs/ast-passes.md`, `docs/covered.md`,
      `docs/not-covered.md`, and `ROADMAP.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [x] Run `just check` (no new `ty` failures beyond baseline),
      `just lint`, full tests, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [x] Record a `sila case` for signature metadata and call-site packing
      (plus a `lesson` for the keyword evaluation-order bug). Run
      `sila facts verify` and `sila sync`, and write
      `goals/call-forms/evidence.md` with `Verdict: PASS`, the
      documented departure from the processor guideline, and a
      `sila/memory-writes/v1` block.
- [x] Remove `.py2apk/jasmin-baseline.json` and temp files. Verify
      `sila clean --repo --dry-run` is clean. Run `sila handoff` and
      record the ID.

## Phase 4 — Closure

- [x] Check all completed tasks in `goals/call-forms/plan.md`.
- [x] Run `sila gate` before the final commit.
- [x] Commit with `(goals/call-forms/goal.md)` under `feat:`.
- [x] Certify: `sila goals certify call-forms --evidence=goals/call-forms/evidence.md`,
      or `sila goals audit call-forms`.
- [x] Run `sila goals`, commit the receipts, and verify `sila goals --json`
      and clean `git status`.
