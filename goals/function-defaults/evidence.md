# Evidence: Support default parameter values on functions and methods

Verdict: PASS

## Implementation Summary

- Phase 1: added `_MethodSignature.parameter_defaults` and shared literal
  default parser `_default_literal` in `Py2APK/compiler_j/types.py`
  supporting `int`, `float`, `bool`, and `str` literals (with unary `-` on
  numbers) while rejecting non-literals, containers, `bytes`, `None`,
  `bool`/`int` mismatches, unsupported descriptors, and defaults on `self`.
  Validated and recorded defaults in `Py2APK/compiler_j/module.py` and
  `Py2APK/compiler_j/indexer.py`, preserving `parameter_defaults` across
  async, generator, async-generator, context-manager, and class member
  signature wrappers, and populating `LocalType.constructor_defaults` for
  explicit `__init__`.
- Phase 2: updated `Py2APK/compiler_j/calls.py` (`_positional_compatible`,
  `_best_signature`, `_select_keywords`, `_ordered_exprs`,
  `_bound_constructor`, `_emit_constructor`) to fill omitted trailing
  positional and missing keyword arguments from `parameter_defaults` on
  project callables while keeping exact-arity precedence and leaving Java
  catalog signatures and lambdas unchanged. Extended
  `Py2APK/stdlib/urllib/request.py` `urlopen(url: str, timeout: int = 0)`
  (milliseconds; `0` means no timeout) to call `setConnectTimeout(timeout)`
  and `setReadTimeout(timeout)` before `getResponseCode()`, added
  `URLConnection` timeout methods to `Py2APK/stdlib_cache.py` and
  `ty-stubs/java/net.pyi`, and touched `Py2APK/stdlib`.
- Phase 3: added table-driven compile, wrapper, rejection, cross-file, and
  `java -Xverify:all` JVM round-trip tests in
  `tests/test_function_defaults.py`, and extended `tests/test_urlopen.py`
  for default, positional, and keyword timeout calls, setter ordering
  before `getResponseCode`, and timeout rejections.
- Phase 4: updated `docs/covered.md`, `docs/not-covered.md`, and
  `ROADMAP.md`.

## Verification Results

- Verification follow-up (commit 4927e6c, 2026-12-18): the indexer now
  rejects an invalid `@dataclass` field default with the same located error
  as the compiler, so a cross-file caller no longer compiles. Test:
  `test_cross_file_invalid_defaults_rejected_by_indexer` (`dataclass_field`).
  Full suite after the change: 234 tests, OK.
- `just check`: exit 0, `ty check --error-on-warning Py2APK tests` passed.
- `just lint`: exit 0, `ruff check .` passed.
- `PYTHONPATH=tests python3 -m unittest tests.test_function_defaults tests.test_urlopen -v`:
  13 tests, OK (including `java -Xverify:all` JVM round-trip tests).
- `python3 -m unittest discover -s tests -v`: 229 tests, OK (confirmed via
  `sila gate`).
- `ripwire . --quality-delta --legend=compact`: exit 0, `gating="0"`,
  `broken_callers="0"`.
- `ripwire . --doc-drift --legend=compact`: exit 0, `drift="0"`,
  `dated="0"`, `clean="57"`.
- `sila facts verify`: exit 0, 57 / 57 blocks verified (100% integrity).
- `sila gate`: exit 0, all checks passed.

## Review Follow-up (PR #13)

Commit `b024dc1` fixes the review findings:

- An implicit base constructor call (a class with no
  `super().__init__`) now passes the default values of a project base
  constructor. Before, it emitted `invokespecial Base/<init>()V`, a
  method that does not exist. A base parameter with no default is now a
  compile error at the class. `_project_constructor` in
  `Py2APK/compiler_j/types.py` is the one constructor lookup with
  defaults; `_bound_constructor` uses it.
- `index_project_types` now rejects an invalid default and a default on
  `self` with `source:line`. Before, the indexer dropped them, so an
  importing file compiled alone did not fail.
- `_dataclass_default_constant` delegates to `_default_literal`, the one
  literal rule. Dataclass results are unchanged (table test).
- `urlopen` disconnects and re-raises when a timeout setter or the
  connect raises.
- Tests assert the rejection texts, the timeout setter values, the
  failure-path `disconnect`, and a negative timeout on the JVM.

Results on 2026-12-17 (UTC): `just check` exit 0, `just lint` exit 0,
`python3 -m unittest discover -s tests -v` 234 tests OK,
`ripwire . --quality-delta --legend=compact` gating 1 (the
`short-horizon-churn` row on `urlopen`, which the review asked to
change), `ripwire . --doc-drift --legend=compact` `drift="0"`.

## Memory Writes

The `sila prime` briefing for this follow-up ran at
2026-12-17T21:56:25Z (exit 0). `sila facts verify` exited 0 with
63 / 63 ledger blocks verified, so the integrity violation count is
0, the same as the 0 of the first run (57 / 57). The delta is 0. The
grounding line reports 11 facts whose files are not on this branch
(they belong to other goal branches). Case `fact_afeb4cbf` is grounded
to `Py2APK/compiler_j/module.py` and `Py2APK/compiler_j/types.py`. The
schema block below takes no timestamp or delta fields, so they are
written here.

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "function-defaults",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "default parameter", "matches": 5},
    {"query": "default argument values", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_6034d490"}, {"id": "fact_afeb4cbf"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_c46d4368a9c0"
  }
}
```
