# Evidence: Support module-constant format templates and specs

## Verification

- `Py2APK.__file__`: `/home/alsadi/proj/py2apk/Py2APK/__init__.py`
- `just check` (`ty check --error-on-warning Py2APK tests`): PASS (0 diagnostics)
- `just lint` (`ruff check .`): PASS (0 errors)
- `tests/idioms/const_format_templates.py`: PASS (CPython == JVM under `-Xverify:all`, 22 lines)
- `tests/test_ast_passes.py` (`const_template` order before `format_builtin`, `run_pass2` idempotence, mutable `global` rejection, bad-template use-line error): PASS
- `tests/test_cli_compile_fstring.py`: PASS
- Full suite (`python3 -m unittest discover -s tests`): 411/411 PASS
- `ripwire . --doc-drift --legend=compact`: 0 drift in `docs/`, `README.md`, `ROADMAP.md`

## Memory Writes

```yaml
# sila/memory-writes/v1
prime:
  timestamp: "2026-12-24T09:27:29Z"
recall:
  - query: "module constant"
    matches: 5
  - query: "text_formats"
    matches: 5
writes:
  - type: case
    id: fact_df03cd25
    files:
      - Py2APK/compiler_j/passes/__init__.py
      - Py2APK/compiler_j/passes/text_formats.py
facts_verify:
  exit_code: 0
  blocks_verified: 225
handoff:
  id: hoff_760212c1e412
```

Verdict: PASS
