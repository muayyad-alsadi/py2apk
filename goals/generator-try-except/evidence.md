# Evidence: Repair `try`/`except` in a generator

Verdict: PASS

## Summary

Repaired `try`/`except`/`finally`, `with`, `contextlib.suppress`, and
`yield from` in synchronous and asynchronous generators, plus generator
and `@contextmanager` compiler state isolation and `yield`-in-`finally`
rejection.

- **Slot-based spill fields & load-before-switch**:
  `self.generator_fields` maps `slot -> (field_name, descriptor)`
  (`name` for first slot, `name$slot` for later slots, including
  captures, named/anonymous handlers, and `$`-prefixed pass locals
  excluding `$yield`). All generator fields load once at method entry
  before `lookupswitch` (outside every `.catch` span); `resume:` labels
  do not reload fields. Every allocated slot is spilled at recorded
  yield marks after compiling the body. `_define_born` is skipped inside
  generators, and `_emit_rethrow` pops `caught` from `self.locals`.
- **Exhaustion on uncaught exception**:
  `_emit_generator_dispatch` writes `$state = -1` right after fetching
  `$state` and before `lookupswitch`. Uncaught exceptions leave
  `$state = -1`, so `hasNext()` returns `False` and a direct `next()`
  throws `java.util.NoSuchElementException`.
- **`yield` in `finally` rejection**:
  `_reject_bad_yields` walks `ast.Try.finalbody` via `_own_nodes`
  (skipping nested `Lambda`, `FunctionDef`, `AsyncFunctionDef`, and
  `ClassDef`) and raises `yield in finally is not supported` in sync
  generators, async generators, and `@contextmanager` functions (before
  `_split_context_body`).
- **State isolation**:
  `_compile_special_method` saves, sets (`_non_final_names(node)`), and
  restores `self.non_final_locals`; `_compile_generator_body` and
  `_context_body` save, reset, and restore `regions`, `loops`,
  `handlers`, `mutable_lists`, `field_list_ids`, and `local_hints`.

## Verification Receipts

| Check | Command | Result |
|---|---|---|
| Type check | `just check` | PASS (`All checks passed!`) |
| Lint | `just lint` | PASS (`All checks passed!`) |
| Targeted tests | `PYTHONPATH=tests python3 -m unittest tests/test_cli_compile_generator.py tests/test_async_generators.py tests/test_try_exits.py tests/test_pythonic_types.py -v` | PASS (all 22 tests, including `-Xverify:all` CPython parity for `tests/idioms/generator_try.py`, runtime `hasNext()`/`next()` exhaustion, and async generator `try`/`except`/`finally`) |
| D8 check | `test_optional_d8_accepts_generator_try_except_classes` | PASS (cached R8/D8 JAR executed `com.android.tools.r8.D8` with exit code 0) |
| Jasmin diff | `just jasmin-diff` | Confirmed only 5 `$gen$1.j` generator classes changed; 0 non-generator classes changed |
| Doc drift | `ripwire . --doc-drift --legend=compact` | PASS (`drift="0" dated="0"` across 86 docs) |
| Quality delta | `ripwire . --quality-delta --legend=compact` | 0 code-quality gating findings (only preexisting `short-horizon-churn` on edited files) |
| Full test suite | `python3 -m unittest discover -s tests -v` | 376 tests in 445s (7m25s; exceeds 5m default gate timeout); 368 passed, 8 pre-existing failures in `templates/*/pyproject.toml` (`ty` warning: `unused-awaitable` renamed to `unused-coroutine`), unrelated to this goal |
| Clean dry-run | `sila clean --repo --dry-run` | No goal residue (only standard `.ruff_cache` and `__pycache__`) |

## Memory Writes

```yaml
# sila/memory-writes/v1
prime:
  timestamp: 2026-12-22T13:58:19Z
recalls:
  - query: VerifyError
    matches: 5
  - query: generator
    matches: 5
  - query: KeyError
    matches: 5
  - query: except
    matches: 5
  - query: finally
    matches: 5
writes:
  - kind: case
    id: fact_5022b0c5
    files:
      - Py2APK/compiler_j/base.py
      - Py2APK/compiler_j/exceptions.py
      - Py2APK/compiler_j/generators.py
      - Py2APK/compiler_j/module.py
  - kind: lesson
    id: fact_9559f6cf
    files:
      - Py2APK/compiler_j/base.py
      - Py2APK/compiler_j/exceptions.py
      - Py2APK/compiler_j/generators.py
      - Py2APK/compiler_j/module.py
facts_verify:
  exit_code: 0
  blocks_verified: 169
  violation_delta: 0
handoff:
  id: hoff_b5b69b80c5f1
```
