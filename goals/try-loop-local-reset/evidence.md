# Evidence: Initialize conditionally born locals once at method entry

## History

Commit `967b0f7` (`[goal: async-with]`) moved `_define_born` defaults to `_born_inits` at method entry for `try`/`with`. This goal unified prologue defaults in `_new_local` via `_stmt_depth` / `_nested_scope`, removed dead `mark` and `_define_born` plumbing, added definite-assignment warnings in `passes/facts.py` + `module.py`, and locked in sync/async/`@contextmanager` regression tests.

## Verification

- `Py2APK.__file__`: `/home/alsadi/proj/py2apk/Py2APK/__init__.py`
- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/try_loop_locals.py`: PASS (CPython == JVM under `-Xverify:all`, 13 lines)
- `tests/test_try_exits.py` (async + `@contextmanager` loop-carried locals + `UserWarning` on maybe-unassigned local with 0 false positives when all branches assign): PASS
- Full suite (`python3 -m unittest discover -s tests`): 411/411 PASS
- `ripwire . --doc-drift --legend=compact`: 0 drift in `docs/`, `README.md`, `ROADMAP.md`

## Memory Writes

```yaml
# sila/memory-writes/v1
prime:
  timestamp: "2026-12-24T09:27:29Z"
recall:
  - query: "_run_body"
    matches: 5
  - query: "_define_born"
    matches: 5
  - query: "VerifyError locals"
    matches: 5
writes:
  - type: lesson
    id: fact_4bc157b6
    files:
      - Py2APK/compiler_j/module.py
      - Py2APK/compiler_j/base.py
      - Py2APK/compiler_j/passes/facts.py
      - Py2APK/compiler_j/exceptions.py
      - Py2APK/compiler_j/loops.py
facts_verify:
  exit_code: 0
  blocks_verified: 225
handoff:
  id: hoff_760212c1e412
```

Verdict: PASS
