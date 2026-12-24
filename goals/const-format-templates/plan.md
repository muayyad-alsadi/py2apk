# Plan: Support module-constant format templates and specs

Read [facts.md](facts.md) first. Prerequisite `text-formats` is already
complete.

## Phase 1 — Baseline and tests

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `module constant` and `text_formats` (also check the Sila lesson
      about module constants in `main_activity.py` / `classes.dex`).
      Run `ripwire . --impact=run_pass2` and `--impact=_func_binds`.
- [ ] Run `just jasmin-snapshot` before editing.
- [ ] Add `tests/idioms/const_format_templates.py` (positive runtime
      cases only) covering: `FMT.format(...)`, `FMT.format_map(m)`,
      plain `PCT % 3`, `PCT % (1, 2)`, `%(k)s`, `%*d`, `format(x, SPEC)`,
      `f"{x:{SPEC}}"`, both `FMT = "..."` and `FMT: str = "..."`,
      unannotated return functions, use in methods/nested functions/
      lambdas/comprehensions/generators/`async def`, out-of-order args
      with side effects, constant also read as plain value, and valid
      runtime shadows (`int` param `PCT`, `sorted([3, 9], key=lambda PCT: PCT % 4)`).
- [ ] Add compile-error, shadowing, and idempotence tests in
      `tests/test_ast_passes.py` and `tests/test_cli_compile_fstring.py`:
      `str` param shadow, `global FMT` reassignment, comprehension
      target shadow, non-string `N = 5; N % 2` untouched, bad template
      error reporting the **use** line, `FMT.format(n)` emitting the
      same Jasmin as `"x={}".format(n)`, `run_pass2` idempotence, and
      registration order.

## Phase 2 — Constant template & spec processor

- [ ] Add `str_constants: dict[str, str]` to `Ctx` in
      `Py2APK/compiler_j/passes/__init__.py` and populate it once in
      `run_pass2` from top-level `AnnAssign` `str` literals (matching
      `_module_constant_literal`), excluding `ctx.global_names`.
- [ ] Add a resolver in `Py2APK/compiler_j/passes/text_formats.py` that
      checks `_func_binds` plus enclosing lambda parameters and
      comprehension targets in `ctx.parents`.
- [ ] Add the `const_template` processor registered **before**
      `format_builtin` in `passes/__init__.py`: swap resolved constant
      `Name` nodes in `.format`, `.format_map`, `%` left operand,
      `format(x, SPEC)`, and `f"{x:{SPEC}}"` for a fresh `ast.Constant`
      stamped with the use site's location. Give a clear error for
      mutable `global` templates.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff` (confirm zero unintended diffs), `just check`,
      `just lint`, full tests, and `ripwire . --quality-delta --legend=compact`.
- [ ] Update `docs/ast-passes.md`, `docs/covered.md`,
      `docs/not-covered.md`, `README.md`, `ROADMAP.md`, and
      `goals/dynamic-format-spec/facts.md` (noting constant specs fold
      at compile time here). Run `ripwire . --doc-drift --legend=compact`
      until `drift="0"`.
- [ ] Record a `sila case` or `lesson`, run `sila facts verify`, write
      `goals/const-format-templates/evidence.md` with `Verdict: PASS`
      and `sila/memory-writes/v1`.
- [ ] Remove `.py2apk/jasmin-baseline.json` and temp files; verify
      `sila clean --repo --dry-run` is clean; run `sila handoff` and
      record the ID.
- [ ] Check all tasks in `plan.md`, run `sila gate`, commit with
      `(goals/const-format-templates/goal.md)` under `feat:`, certify
      via `sila goals certify`, and reconcile `sila goals`.
