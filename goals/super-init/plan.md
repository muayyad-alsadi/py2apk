# Plan: Support super().__init__ on Java base classes

Design is fixed in [`facts.md`](facts.md). This is a top-5 priority goal
that unblocks the pending `socket` goal and exception error subclasses.

## Phase 1 — Constructor detection and lowering

- [x] Run `sila prime` and `sila recall "super().__init__ UnknownHostException"`.
      Claim the goal. Run `ripwire . --impact=SYM --legend=compact` for each
      function to edit: `_compile_method`, `_emit_default_constructor`,
      `_lower_super_call`, `_find_method`, `_bound_constructor`, and
      `_runtime_catalog`.
- [x] Add one shared direct-constructor helper for Java catalog rows and
      project base `LocalType` metadata. Use it for explicit
      `super().__init__`, implicit no-arg validation, and Java `new`
      constructor lookup. Do not walk inherited constructors. Apply
      `_reject_newer_api` only to Java catalog constructors.
- [x] In `Py2APK/compiler_j/base.py`, add compiler state for the one pending
      explicit super init node, such as `_pending_super_init: ast.Call | None`.
      In `module.py`, detect a first-statement `super().__init__(...)`
      expression statement, set the pending node around only that statement,
      clear it in `finally`, skip the implicit no-arg call when present, and
      keep the implicit call otherwise. Preserve body statements and the
      constructor return rule.
- [x] Validate implicit no-arg super calls for both
      `_emit_default_constructor` and an explicit `__init__` without a
      first-statement super call. Reject a project base that requires
      constructor arguments. For a Java base with direct `<init>` rows and no
      zero-arg row, reject. Keep legacy emission when a Java catalog has no
      `<init>` rows at all.
- [x] In `Py2APK/compiler_j/calls.py`, map `super().__init__` to `<init>`
      only when it matches the pending first statement in a constructor.
      Resolve direct Java base constructors and direct project base
      constructor metadata, including project keyword and dataclass default
      arguments. Reject duplicate, later, nested, lambda, assignment, return,
      and non-constructor calls with clear errors before any bridge path.
      Keep `super().other_method(...)` unchanged.
- [x] Add `java/net/UnknownHostException` with super `java/io/IOException` to
      `Py2APK/stdlib_cache.py` `_runtime_catalog`. Add the missing no-arg and
      String constructor rows for `Throwable`, `Exception`,
      `RuntimeException`, `IOException`, and the unknown-host exception;
      keep the existing `IOException` String row.
- [x] Update `ty-stubs/java/net.pyi` to import `IOException` and define
      `UnknownHostException(IOException)` with overloaded no-arg and `str`
      constructors. Add the no-arg `IOException` overload to
      `ty-stubs/java/io.pyi`.

## Phase 2 — Proof in `tests/test_super_init.py`

- [x] Add table-driven compile tests: Java base with only
      `<init>(String)V` emits one explicit call and no duplicate; no-arg
      super works; `super().other_method` unchanged; a class with no base and
      a class with an interface base call `java/lang/Object/<init>()V`;
      project base positional and keyword super constructor works including
      cross-file; dataclass base keyword and default arguments work; a
      multi-level project chain has one super call per constructor; and the
      API level check applies to a Java base constructor.
- [x] Add a rejection test that a direct base with no matching constructor
      fails even when an ancestor has a matching constructor.
- [x] Add JVM round-trip test with `java -Xverify:all` (skipped when JDK or
      Jasmin is absent) for an `Exception` subclass using
      `super().__init__(message)`. Throw and catch it, check `getMessage()`
      through a Java driver, and check `Error(Exception)` still works.
- [x] Add rejection table tests: super init not first statement; duplicate
      super call; super init in a non-constructor method; super init in a
      lambda or nested function; super init in assignment or return; wrong
      args or type; unknown base constructor; keyword argument with no
      parameter names; explicit super init on a Java base with no matching
      constructor; missing no-arg base constructor for a generated default
      constructor and for an explicit `__init__` without super; and a Java
      base constructor newer than `minSdkVersion`.
- [x] Add a runtime catalog compile test for
      `class gaierror(UnknownHostException)` with
      `super().__init__(message)` against the cached stdlib catalog, and check
      the `UnknownHostException` superclass row.
- [x] Run `python3 -m unittest tests.test_super_init -v`, `just check`,
      `just lint`, and the full unit suite.

## Phase 3 — Documentation and closeout

- [x] Update `docs/covered.md` for constructor chaining, direct base
      resolution, implicit no-arg validation, and keyword/default arguments.
      `ROADMAP.md` needs no edit: no line in it names this blocker. Its one
      `urllib-errors` line is still true. Leave `URLError` and
      `HTTPError` out of scope in `docs/not-covered.md`; this goal only
      removes their constructor blocker.
- [x] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [x] Run `sila facts verify`, write `goals/super-init/evidence.md` with a
      standalone `Verdict: PASS` line and `## Memory Writes`, commit with
      `[goal: super-init]`, certify, run `sila goals`, and run
      `sila handoff`.
