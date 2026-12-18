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
- Review fixes for PR #12:
  - `_super_init_error` in `Py2APK/compiler_j/module.py` checks the position
    of each `super().__init__` call before implicit validation. A misplaced
    call now gets the placement error at its own line. This includes nested
    functions, which failed before with `unsupported statement FunctionDef`.
  - `super(Cls, self).__init__` now gets its own error message.
  - `_validate_implicit_super_init` now calls `_direct_constructor`. That
    helper is the one place that builds the direct base constructor.
  - `_validate_implicit_super_init` skips `java/lang/Object`.
    `tests/test_cli_compile_command.py` failed at `65b40e0` without this:
    its `jars.db` is empty, and the check read a missing `methods` table.
  - New tests cover generator, context manager, async, and async generator
    bodies, `super(Cls, self)`, nested functions, the API level of an
    implicit call, and the constructors in `ty-stubs/java/net.pyi` and
    `ty-stubs/java/io.pyi`.
- Second review fixes for PR #12:
  - A read of `self` in `super().__init__(...)` arguments is now a compile
    error. Before, `super().__init__(self.text)` compiled to `aload_0`
    reads before the base constructor ran, which the JVM verifier rejects.
  - A docstring can come before `super().__init__(...)`. Before, the call
    after a docstring got the placement error.
- Rebase on `main` after PRs #11, #13, #14, and #15:
  - `_implicit_super_init` handles a project base. It passes the default
    values of the base, and fails when a parameter has no default. For a
    Java base it calls `_validate_implicit_super_init`, which now checks
    only Java constructors.
  - `_direct_constructor` gets project constructors from
    `_project_constructor`, so an explicit `super().__init__(...)` also
    fills omitted default values of a project base.
  - New tests cover an omitted default, a keyword after an omitted
    default, a missing required argument, and a JVM `-Xverify:all` run.
- Phase 3:
  - Updated `docs/covered.md` with constructor chaining, direct base
    resolution, keyword/default arguments, and implicit no-arg validation.
    Left `URLError` and `HTTPError` out of scope in `docs/not-covered.md`.
  - Removed `super()` from the list of positional-only calls in
    `docs/not-covered.md`, because keyword arguments compile there.
  - `ROADMAP.md` has no change. A search for `super`, `constructor`,
    `__init__`, `UnknownHostException`, and `URLError` found no line that lists this
    blocker.

## Verification Results

These results are from 2026-12-18, after the rebase on `main`.

- `python3 -m unittest discover -s tests -p test_super_init.py`:
  Ran 11 tests in 4.893s — OK (including JVM `-Xverify:all` round-trip).
- `just check`: `ty check --error-on-warning Py2APK tests` — All checks passed!
- `just lint`: `ruff check .` — All checks passed!
- `python3 -m unittest discover -s tests`: Ran 282 tests in 91.075s — OK.
- `ripwire . --quality-delta=origin/main..HEAD --legend=compact`:
  `gating="0"`, exit 0.
- `ripwire . --doc-drift --legend=compact`: `drift="0"`, `clean="62"`.
- `sila facts verify`: exit 0.

## Memory Writes

The `sila/memory-writes/v1` schema has no field for the first two facts, so
they are here:

- Briefing: `sila prime` ran at 2026-12-18T00:36:12+03:00, exit 0. This is
  the review session. The time of the first session was not recorded.
- `sila facts verify` ran at 2026-12-18T00:36:14+03:00, exit 0. Violation
  delta: 0. The ledger was intact with 61 of 61 blocks before the lesson
  below, and intact with 62 of 62 blocks after it.
- Lesson `fact_f68595ed` is grounded to `Py2APK/compiler_j/calls.py` and
  `tests/test_cli_compile_command.py`.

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
    {"query": "super().__init__ UnknownHostException", "matches": 1},
    {"query": "super().__init__ first statement of __init__ placement", "matches": 5},
    {"query": "no such table: methods", "matches": 5}
  ],
  "memos": [],
  "lessons": [{"id": "fact_f68595ed"}],
  "cases": [{"id": "fact_ecf6ef41"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_4aae6e63932a"
  }
}
```
