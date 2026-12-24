# Plan: Initialize conditionally born locals once at method entry

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Run `sila prime` and record the time. Run `sila recall` for `_run_body`,
      `_define_born`, and VerifyError locals. Run
      `ripwire . --impact=_new_local`, `--impact=_run_body`, and
      `--impact=_define_born` with `--legend=compact`.
- [ ] Add `tests/idioms/try_loop_locals.py` (with `def main(args: list[str]) -> None:`
      and built-in `ValueError`) covering:
      - `for` and `while` loops with `int`, `float`, `bool`, `str | None`, and
        list locals born in `try`, `with`, `contextlib.suppress`, and nested `try`
      - assignment on iteration 0, raise on iteration 1, handler reads old
        value (do NOT read an unassigned local on iteration 0)
      - `continue`/`break` through `finally`, two `try` blocks in one loop,
        read after loop, constructor/method case
      - locals born in `except`, `else`, `finally`, `if`, and `for` loop bodies
        (confirm `try`/`with` rows pass today and the other 5 fail with
        `VerifyError`).
- [ ] Add async-function and `@contextmanager` loop-carried local tests in
      `tests/test_try_exits.py` under `-Xverify:all`, plus unit tests
      verifying a compile-time warning is emitted for a maybe-unassigned
      conditionally born local and NOT emitted when all branches assign it.
- [ ] Run `just jasmin-snapshot` before editing compiler files.

## Phase 2 — Unify prologue defaults in `_new_local` and remove dead plumbing

- [ ] Track statement nesting depth (reset per method, async body, and context
      body; isolated from lambda bodies; excluded in generators) and record a
      slot default in `_new_local` (`Py2APK/compiler_j/module.py:440`) whenever
      a slot is created at nesting depth > 0.
- [ ] Remove dead `mark` plumbing and `_define_born` (`Py2APK/compiler_j/module.py:1884`,
      `Py2APK/compiler_j/base.py:1129`, `Py2APK/compiler_j/exceptions.py:117`)
      once `_new_local` covers all conditionally born locals; keep prologue
      insertion working across `_compile_method`, `_compile_async_body`, and
      `_context_body`.
- [ ] Add lightweight definite-assignment tracking in
      `Py2APK/compiler_j/passes/facts.py` and emit the compile-time warning
      from `Py2APK/compiler_j/module.py` when a conditionally born local may
      be read before assignment.
- [ ] Verify `-Xverify:all` passes on all cases in `tests/idioms/try_loop_locals.py`
      and `tests/test_try_exits.py`, and that output matches CPython.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff` and verify only expected method-entry default
      stores and removed duplicates appear; delete `.py2apk/jasmin-baseline.json`.
- [ ] Update `docs/covered.md` (locals born in `try`/`with`/`except`/`else`/
      `finally`/`if`/loops) and `docs/not-covered.md` (`UnboundLocalError`
      non-goal); run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`. Verify `Py2APK.__file__`
      is inside the repository.
- [ ] Run cleanup (`sila clean --repo --dry-run` clean, no leftover temp files).
- [ ] Record a `sila lesson`, run `sila facts verify`, write
      `goals/try-loop-local-reset/evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`), `Py2APK.__file__`, commit `967b0f7` history,
      and standalone `Verdict: PASS`, run `sila handoff`, `sila gate`, commit
      with `(goals/try-loop-local-reset/goal.md)` under `fix:`, certify via
      `sila goals certify`, and reconcile `sila goals`.
