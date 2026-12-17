# Evidence: Support super().__init__ on Java base classes

Verdict: PASS

## Implementation Summary

- Phase 1:
  - Added `_pending_super_init` state and `_validate_implicit_super_init`
    stub to `_CompilerCore` in `Py2APK/compiler_j/base.py`.
  - Added `_first_super_init` in `Py2APK/compiler_j/module.py` to detect a
    bare first-statement `super().__init__(...)` expression in `__init__`,
    guard it with `_pending_super_init` in a `try`/`finally`, skip the
    implicit no-arg call when present, and validate implicit no-arg calls
    in both `_compile_method` and `_emit_default_constructor`.
  - Added shared direct-constructor helpers `_direct_catalog_constructor`
    and `_direct_constructor` in `Py2APK/compiler_j/calls.py`, wired them
    into `_bound_constructor`, `_lower_super_init`, and
    `_validate_implicit_super_init` without walking inherited constructors.
    Enforced `_reject_newer_api` on Java catalog constructors only.
    Rejected duplicate, later, nested, lambda, assignment, return, and
    non-constructor `super().__init__` calls before any bridge path.
  - Added `_RUNTIME_EXCEPTION_METHODS` in `Py2APK/stdlib_cache.py` with
    missing no-arg and `String` `<init>` rows for `Throwable`, `Exception`,
    `RuntimeException`, and `IOException` (preserving existing
    `IOException(String)` and `UnknownHostException` rows).
  - Updated `ty-stubs/java/io.pyi` and `ty-stubs/java/net.pyi` with
    `@overload` no-arg and `str` `__init__` signatures.
- Phase 2:
  - Added `tests/test_super_init.py` with table-driven compile tests,
    direct-base-only rejection tests, API level gating tests, rejection
    table tests, runtime catalog `gaierror(UnknownHostException)` checks,
    and a JVM `-Xverify:all` round-trip test for `CustomError(Exception)`
    and `py2apk.Error`.
- Phase 3:
  - Updated `docs/covered.md` with constructor chaining, direct base
    resolution, keyword/default arguments, and implicit no-arg validation.
    Left `URLError` and `HTTPError` out of scope in `docs/not-covered.md`.

## Verification Results

- `python3 -m unittest discover -s tests -p test_super_init.py -v`:
  Ran 7 tests in 4.836s — OK (including JVM `-Xverify:all` round-trip).
- `just check`: `ty check --error-on-warning Py2APK tests` — All checks passed!
- `just lint`: `ruff check .` — All checks passed!
- `python3 -m unittest discover -s tests -v`: 228/229 passed in parallel
  run; the 1 transient `test_urlopen.py` failure was caused by a concurrent
  worktree overwriting `~/.cache/py2apk/stdlib_j/urllib/request.j`, and
  re-running `touch Py2APK/stdlib && python3 -m unittest discover -s tests -p test_urlopen.py -v`
  passed 6/6 (OK).
- `ripwire . --quality-delta --legend=compact`: `gating="0"`, exit 0.
- `ripwire . --doc-drift --legend=compact`: `drift="0"`, `clean="57"` of
  57 docs, exit 0.
- `sila facts verify`: exit 0, 56 / 56 blocks verified (100% integrity).

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "super-init",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "super().__init__ constructor java base", "matches": 5},
    {"query": "invokespecial <init> super", "matches": 5},
    {"query": "super().__init__ UnknownHostException", "matches": 1}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_ecf6ef41"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_c7042433b565"
  }
}
```
