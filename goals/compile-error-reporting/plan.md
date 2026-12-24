# Plan: Report each compile error with its file and line, and compile module-level calls

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [ ] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [ ] Find each `raise` of `JasminCompilerError` that can leave
      `compile_project`. Use
      `ripwire . --callers=index_project_types --format=lines`.
- [ ] Add tests in `tests/test_cli_compile_command.py`: the two errors above,
      and one more from the index phase, print one line with the file and the
      line, exit with 1, and show no traceback.
- [ ] Add `tests/idioms/module_level_calls.py`: `P = D.pop("a")`, a call of a
      function above it, a method call, and a name that uses `P`.

## Phase 2 — Implementation

- [ ] Catch the error in one place in `compile_project`, and add the import
      line of the user.
- [ ] Compile a module-level assignment from a call in `<clinit>`.
- [ ] Show the Python message of an error in a module-level statement.

## Phase 3 — Verification and closure

- [ ] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_command.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `fix:`, certify, and reconcile `sila goals`.
