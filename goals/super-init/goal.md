# Goal: Support super().__init__ on Java base classes

## Goal Description

Allow a project `__init__` to call `super().__init__(...)` as its first
statement, map Python `__init__` to the JVM `<init>` constructor, resolve
direct base constructors for Java and project bases without inherited
constructor fallback, and stop emitting the implicit no-arg super
constructor call when an explicit super call is present. Validate implicit
no-arg super calls for generated and explicit constructors, and add the
runtime catalog rows and stubs that exception subclasses need. This unblocks
`gaierror(UnknownHostException)` in the pending `socket` goal and
`URLError`/`HTTPError` exception subclasses.

This is a top-5 priority goal from `docs/not-covered.md` and `ROADMAP.md`.

## Dependencies & Execution Order
- **Mode**: Independent (disjoint, parallelizable)
- **Depends On**: none
- **Sequence**: 17
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/module.py
- Py2APK/compiler_j/calls.py
- Py2APK/compiler_j/indexer.py
- Py2APK/compiler_j/types.py
- Py2APK/compiler_j/base.py
- Py2APK/stdlib_cache.py
- ty-stubs/java/net.pyi
- ty-stubs/java/io.pyi
- tests/test_super_init.py
- docs/covered.md
- docs/not-covered.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/super-init/facts.md`](facts.md)
- **Execution Plan**: [`goals/super-init/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/super-init/goal.md)` or `[goal: super-init]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/super-init/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
