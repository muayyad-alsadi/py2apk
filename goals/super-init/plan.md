# Plan: Support super().__init__ on Java base classes

Design is fixed in [`facts.md`](facts.md). This is a top-5 priority goal
that unblocks the pending `socket` goal and exception error subclasses.

## Phase 1 — Constructor detection and lowering

- [ ] Run `sila prime` and `sila recall "super().__init__ UnknownHostException"`.
      Claim the goal. Run `ripwire . --impact=SYM --legend=compact` for
      each function to edit.
- [ ] In `Py2APK/compiler_j/module.py`, make constructor emission detect a
      first-statement `super().__init__(...)` expression statement, skip the
      implicit no-arg `invokespecial` when present, and keep it otherwise.
      Emit one super `<init>` call and preserve body statements.
- [ ] In `Py2APK/compiler_j/calls.py`, map `super().__init__` to `<init>`,
      resolve Java catalog base constructors and project base
      `LocalType.constructor` metadata, support existing keyword/default
      argument ordering, and apply API-level checks. Reject super init
      outside the first statement of `__init__`.
- [ ] Validate default/implicit constructors when the base has no no-arg
      constructor; reject with a clear error instead of producing invalid
      bytecode.
- [ ] Add `java/net/UnknownHostException` and its message constructor to
      `Py2APK/stdlib_cache.py` `_runtime_catalog` and
      `ty-stubs/java/net.pyi`; keep runtime catalog class hierarchy
      consistent.

## Phase 2 — Proof in `tests/test_super_init.py`

- [ ] Add table-driven compile tests: Java base with only
      `<init>(String)V` emits one explicit call and no duplicate; no-arg
      super works; project base positional/keyword super constructor works
      including cross-file; `super().other_method` unchanged; API level
      check applies to base constructor.
- [ ] Add JVM round-trip test with `java -Xverify:all` (skipped when
      JDK/Jasmin absent) for `Exception` subclass `super().__init__(message)`
      rethrow/catch and message retrieval.
- [ ] Add rejection table tests: super init not first statement, in
      non-constructor method, duplicate super call, wrong args/type,
      unknown base constructor, and missing no-arg base constructor for
      implicit constructor.
- [ ] Run `python3 -m unittest tests.test_super_init -v`, `just check`,
      `just lint`, and full unit suite.

## Phase 3 — Documentation and closeout

- [ ] Update `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`
      for constructor super calls and the resolved `gaierror`/`URLError`
      enabler. Note `goals/socket` can proceed.
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/super-init/evidence.md` with a
      standalone `Verdict: PASS` line and `## Memory Writes`, commit with
      `[goal: super-init]`, certify, run `sila goals`, and run
      `sila handoff`.
