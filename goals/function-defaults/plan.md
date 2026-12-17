# Plan: Support default parameter values on functions and methods

Design is fixed in [`facts.md`](facts.md). This is a top-5 priority goal
and the first consumer is `urllib.request.urlopen(url, timeout=...)`.

## Phase 1 — Parser and metadata

- [ ] Run `sila prime` and `sila recall "default argument values"`. Claim
      the goal. Run `ripwire . --impact=SYM --legend=compact` for each
      function to edit.
- [ ] In `Py2APK/compiler_j/module.py`, validate `node.args.defaults` on
      functions, methods, and constructors: trailing positions only, literal
      values matching annotated parameter types, clear errors for
      non-literal/mismatch. Keep existing unsupported argument forms
      rejected.
- [ ] Extend `LocalType`/`_MethodSignature` metadata and
      `Py2APK/compiler_j/indexer.py` to record function, method, and
      constructor defaults for same-file and cross-file sources while
      preserving dataclass `constructor_defaults`.
- [ ] Ensure body parameter binding still binds every parameter slot
      without evaluating default expressions.

## Phase 2 — Call-site filling and urlopen timeout

- [ ] In `Py2APK/compiler_j/calls.py`, pass recorded project defaults into
      named/positional ordering for module functions, methods, and
      constructors. Fill omitted trailing args and missing keywords, while
      keeping existing errors for unknown/duplicate/missing required
      arguments.
- [ ] Extend `Py2APK/stdlib/urllib/request.py` `urlopen` with
      `timeout: int = 0`; call `setConnectTimeout(timeout)` and
      `setReadTimeout(timeout)` before connecting. Add both methods to
      `Py2APK/stdlib_cache.py` `_RUNTIME_METHODS` and
      `ty-stubs/java/net.pyi`.
- [ ] Run `touch Py2APK/stdlib`.

## Phase 3 — Proof in `tests/test_function_defaults.py` and `tests/test_urlopen.py`

- [ ] Add table-driven compile tests for module function positional and
      keyword default omission, multiple trailing defaults, negative/false/
      string/float defaults, class method defaults, user constructor
      defaults, cross-file imports, and dataclass regression.
- [ ] Add rejection table tests for non-literal default, mismatched type,
      unsupported parameter forms, missing required arg, extra arg, unknown
      keyword, duplicate keyword, and bad `timeout` argument type.
- [ ] Add JVM round-trip test with `java -Xverify:all` (skipped if
      JDK/Jasmin absent) verifying default values reach the callee for
      positional and keyword calls.
- [ ] Extend `tests/test_urlopen.py` to assert `urlopen` compile with and
      without `timeout=` and that `setConnectTimeout`/`setReadTimeout`
      receive the supplied/default value; keep existing loopback tests green.
- [ ] Run `python3 -m unittest tests.test_function_defaults tests.test_urlopen -v`,
      `just check`, `just lint`, and full unit suite.

## Phase 4 — Documentation and closeout

- [ ] Update `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md` for
      function defaults and shipped `urlopen(timeout=...)`; retain unsupported
      default forms in not-covered docs.
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/function-defaults/evidence.md`
      with a standalone `Verdict: PASS` line and `## Memory Writes`,
      commit with `[goal: function-defaults]`, certify, run `sila goals`,
      and run `sila handoff`.
