# Facts: Initialize conditionally born locals once at method entry

## History

- 2026-12-22: During the `generator-try-except` critique, `_run_body` /
  `_define_born` was found to emit default stores inside loop bodies, resetting
  `try`-born locals to `0`/`null` on every pass.
- 2026-12-24, commit `967b0f7` (`[goal: async-with]`): moved `_define_born`
  defaults to `_born_inits` (tracked by `_born_slots`) and prepended them at
  method entry in `_compile_method`, `_compile_async_body`, and `_context_body`.

## Measured

2026-12-24, commit `fdd4f8a` (35 programs run on CPython and JVM with
`-Xverify:all` during multi-model critique):
- `try` or `with` in a loop (normal function, constructor, method, async,
  generator, `@contextmanager`, nested function): **passes and matches CPython**.
- Local born in `except`, `else`, or `finally`, then read: **JVM `VerifyError`**.
- Local born in `if i == 0: x = 5`, then read (no `try`): **JVM `VerifyError`**.
- Local born in `for i in ...: x = i`, then read after loop: **JVM `VerifyError`**.
- Local read before any assignment: JVM prints `0`/`None`; CPython raises
  `UnboundLocalError`.

## Current State

- `_run_body` (`Py2APK/compiler_j/exceptions.py:117`) computes an unused `mark`
  and calls `_define_born` (`Py2APK/compiler_j/module.py:1884`, abstract stub
  at `Py2APK/compiler_j/base.py:1129`), which ignores `mark` and appends
  defaults to `_born_inits`.
- Prologue insertion happens in three places: `Py2APK/compiler_j/module.py:1755`,
  `Py2APK/compiler_j/async_await.py:901`, and
  `Py2APK/compiler_j/generators.py:691`.
- Because only `_run_body` calls `_define_born`, locals first assigned in
  `except`, `else`, `finally`, `if`, or loop bodies receive no prologue default
  and fail JVM bytecode verification.
- `_new_local` (`Py2APK/compiler_j/module.py:440`) is the single place where
  new local slots are allocated.
- No sync idiom test in `tests/idioms/` currently covers loop-carried
  `try`-born locals.

## Constraints

- Track defaults by local slot (not name), because `except ... as e` removes
  names from the active scope.
- Exclude generators (their fields already hold defaults) and lambda bodies
  (lambdas have their own local slots and must not inject defaults into the
  enclosing method).
- Reset nesting depth for each method, async body, and context body.
- Every valid Python program in the test suite must pass `-Xverify:all` and
  D8, and print the same text on CPython and the JVM.
- Emit a clear compile-time warning (not a hard error) when a conditionally
  born local is read along a path where it may not have been assigned, with
  no false positives when all branches assign it.
- Run tests from the repository root and record `Py2APK.__file__` inside the
  repo in `evidence.md` (avoid stale `site-packages/Py2APK`).
- No new dependency.

## Non-Goals

- Raising runtime `UnboundLocalError` when a never-assigned local is read:
  the JVM reads the default (`0`/`None`). Document this in
  `docs/not-covered.md`; do not put an unassigned-first-iteration read in a
  CPython-parity idiom test.

## Git Pin Points
- goal created: `98ca567`
- goal first verification passed: `8a2b216`
- goal last verification passed: `8a2b216`
