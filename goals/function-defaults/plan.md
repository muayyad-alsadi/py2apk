# Plan: Support default parameter values on functions and methods

Design is fixed in [`facts.md`](facts.md). This is a top-5 priority goal
and the first consumer is `urllib.request.urlopen(url, timeout=...)`.

Coordination: `goals/super-init` touches the same compiler files. Run this
goal after sequence 17, or agree on the single `_MethodSignature` default
field and constructor-default path before editing.

## Phase 1 — Parser, literal rule, and metadata

- [ ] Run `sila prime` and `sila recall "default argument values"`. Claim
      the goal. Run `ripwire . --impact=SYM --legend=compact` for each
      function to edit, including `_function_signature`,
      `_method_signature`, `_best_signature`, `_select_signature`,
      `_select_keywords`, `_ordered_named`, `_emit_constructor`, and
      `_class_member_signature`.
- [ ] In `Py2APK/compiler_j/types.py`, add one shared default-literal
      parser that returns a normalized `ast.Constant` or a clear reason.
      Reuse the dataclass literal rule: int, float, bool, and str only;
      unary minus on numeric literals; reject bool used as int, int used
      as bool, non-literal expressions, names, calls, containers, bytes,
      `None`, and unsupported descriptors (`double`, `long`, class,
      array, and generic types). Keep dataclass behavior unchanged and
      expose the helper to the compiler and indexer.
- [ ] In `Py2APK/compiler_j/module.py`, validate `node.args.defaults` on
      functions, methods, and constructors. Align defaults with the last
      N entries of `node.args.args` before removing `self`. Reject a
      default on `self`, too many defaults, mismatched literal types,
      and all existing unsupported argument forms with source-located
      errors. Record defaults as `parameter_defaults` on
      `_MethodSignature`; keep the field at the end of the dataclass so
      current positional callers stay valid.
- [ ] In `Py2APK/compiler_j/indexer.py`, record defaults on every
      project function, method, and explicit constructor signature for
      same-file and cross-file sources. Align defaults with the full
      `args.args` list, not the filtered annotated list. Set
      `LocalType.constructor_defaults` for explicit `__init__` and keep
      the existing dataclass path. Preserve defaults through every
      `_MethodSignature` copy: `_class_member_signature`,
      `_promise_signature`, `_bind_async_generators`, and the indexer
      async, generator, and context-manager signature builders. This
      expands support to all project callables the compiler already
      indexes, with no new callable forms.
- [ ] Ensure body parameter binding still binds every parameter slot
      and does not evaluate default expressions in the callee body.

## Phase 2 — Call resolution and urlopen timeout

- [ ] In `Py2APK/compiler_j/calls.py`, make signature selection accept
      omitted trailing positional arguments for project signatures with
      defaults. Use the required-parameter count and match actual
      argument types against the leading parameters. Keep exact-arity
      matches first, keep existing ambiguity behavior, and never apply
      defaults to Java catalog signatures.
- [ ] Pass `signature.parameter_defaults` through `_select_keywords`,
      `_ordered_exprs`, `_ordered_named`, `_resolve_ordered_slots`, and
      the constructor path. Fill omitted trailing positional slots and
      missing named slots in parameter order. Fill a defaulted earlier
      parameter when a later keyword is supplied. Keep errors for too
      many arguments, unknown/duplicate/overlapping keywords, and missing
      required arguments, preserving current text and style where tests
      assert it.
- [ ] In `_bound_constructor` and `_emit_constructor`, use one constructor
      defaults source. Copy `LocalType.constructor_defaults` into the
      returned `_MethodSignature` defaults and use that signature map at
      emission so explicit constructors, dataclasses, and inheritance
      cannot drift. Leave Java method calls and lambdas on their current
      rules.
- [ ] Extend `Py2APK/stdlib/urllib/request.py` `urlopen` with
      `timeout: int = 0`. Document that `timeout` is milliseconds, not
      CPython seconds, and that 0 means no timeout. Call
      `setConnectTimeout(timeout)` and `setReadTimeout(timeout)` before
      connecting or calling `getResponseCode()`. Negative values keep
      Java `URLConnection` behavior. Keep scheme check, headers, status
      check, read, and close behavior unchanged.
- [ ] Add `java/net/URLConnection.setConnectTimeout(I)V` and
      `java/net/URLConnection.setReadTimeout(I)V` to
      `Py2APK/stdlib_cache.py` `_RUNTIME_METHODS` and
      `ty-stubs/java/net.pyi` under `URLConnection`. `HttpURLConnection`
      inherits both through `_RUNTIME_CLASSES`. Run `touch Py2APK/stdlib`.

## Phase 3 — Proof in tests

- [ ] Add table-driven compile tests in `tests/test_function_defaults.py`
      for module function positional and keyword omission, multiple
      trailing defaults, mixed required and defaulted parameters,
      filling an earlier default when a later keyword is supplied,
      negative/false/string/float defaults, class method defaults, user
      constructor defaults, cross-file function/method/constructor
      imports, and dataclass regression.
- [ ] Add wrapper regression compile tests for an async function, a
      generator function, and a context-manager function/method with an
      omitted default. Check that each wrapper keeps the default and
      does not reject a valid call.
- [ ] Add rejection table tests for non-literal default, name/call/
      expression default, mutable literal/container, bytes/None/
      unsupported descriptor, bool/int mismatch, mismatched type,
      default on `self`, unsupported parameter forms, missing required
      arg, extra arg, unknown keyword, duplicate keyword, keyword and
      positional overlap, and Java calls that omit arguments. Confirm
      lambdas and Java methods keep their old rules.
- [ ] Add JVM round-trip test with `java -Xverify:all` (skipped if
      JDK/Jasmin absent) verifying default values reach module functions,
      methods, and explicit constructors for positional and keyword
      calls. Include multiple defaults and earlier-default filling.
- [ ] Extend `tests/test_urlopen.py` to cover `urlopen` with no timeout,
      positional timeout, and keyword timeout. Assert compiled calls pass
      the supplied or default value to the connect and read timeout
      setters before `getResponseCode`, reject bad timeout types and extra
      arguments, and keep existing loopback tests green.
- [ ] Run `python3 -m unittest tests.test_function_defaults
      tests.test_urlopen -v`, `just check`, `just lint`, and the full
      unit suite.

## Phase 4 — Documentation and closeout

- [ ] Update `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`:
      mark `function-defaults` shipped; remove `timeout=` from the
      out-of-scope list; document supported literal default types,
      trailing-only rule, positional/keyword filling, and all project
      callable forms; document `timeout` in milliseconds, 0 as no
      timeout, and Java negative-value behavior; keep unsupported forms
      in not-covered docs.
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Record one grounded memory write (`sila memo`, `sila lesson`, or
      `sila case` for the shared default metadata and resolution
      mechanism). Run `sila gate` before commit.
- [ ] Run `sila facts verify`, write `goals/function-defaults/evidence.md`
      with a standalone `Verdict: PASS` line and `## Memory Writes`,
      commit with `[goal: function-defaults]`, certify, run `sila goals`,
      run `sila handoff`, and check that `git status` is clean.
