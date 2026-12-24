# Facts: Fix chained assignment of mutable containers (`a = b = [1]`, `[]`, `{}`, `set()`)

## Measured

2026-12-24, commit `ea2e340` (105 JVM vs CPython probes + prototype during
multi-model critique):
- **Silent wrong output today:**
  - `a = b = [1]; a += [2]` -> JVM `[1, 2] [1]`, CPython `[1, 2] [1, 2]`
  - `a = b = [1]; a *= 2` -> JVM `[1, 1] [1]`, CPython `[1, 1] [1, 1]`
  - both names annotated, then `b.append(2)` -> JVM `[1] [1, 2]`
  - nested `def` / `nonlocal` / `lambda` mutating `b` -> JVM `[1] [1, 2]`
  - `a = t.items = [1]; t.items.append(2)` -> JVM `[1, 2] [1]`
  - `t.items = u.items = [1]` / `self.p = self.q = [1]` -> second stays `[1]`
  - `a = (b := [1]); a.append(2)` -> JVM `[1, 2] [1]`
- **Refused today:** `append`, `del`, slice assignment, `sort`,
  `xs = [1]; a = b = xs; b.append(2)`, `a = b = c = [1]`, and every chained
  empty `[]`, `{}`, `set()`.
- **Crash today:** `a = [1] if c else [2]; a.append(3)` compiles then crashes
  with VerifyError (stale `list_sink` in `_conditional`).

## Current State

- `writer-scans` and `list-iadd-inplace` have landed.
- `_note_list_target` (`Py2APK/compiler_j/passes/facts.py:151`) skips
  `len(statement.targets) != 1` and keeps only the last origin per name
  (dropping cross-branch aliases).
- `_chained_assign` (`Py2APK/compiler_j/places.py:477`) calls `_hold_value`
  with `list_sink = None`, emitting a fixed array `[T` that `_local_value`
  copies into separate `ArrayList`s per target.
- `_hint_locals` (`Py2APK/compiler_j/hints.py:32`) infers empty-container
  types only on the mutated name, not on chained aliases.
- `_grown_fields` (`Py2APK/compiler_j/infer.py:1140`) does not link fields
  that share a value or infer all targets of `self.p = self.q = []`.
- `_conditional` (`Py2APK/compiler_j/expr.py:476`) leaks `list_sink`.

## Constraints

- Lower non-constant function-body chained assignments in Pass 2
  (`$chain = v; a = $chain; b = $chain`) before `closures_nested` and
  `function_facts` (following `AGENTS.md` Pass-2 processor guideline).
- Evaluate the RHS once, then store targets left to right.
- Constant chains (`a = b = 3`, `a = b = None`) keep their current output.
- No program may change from refused to silently wrong: merge alias groups
  across branches, clear `list_sink` in `_conditional`, and reject
  `a = d['k'] = [1]` / `d['k'] = a; a.append(2)` with a clear compile error.
- Reject conflicting inferred element types (`a = b = []; a.append(1); b.append("x")`)
  with a clear compile error.
- Use `PYTHONHASHSEED=0` when running `just jasmin-snapshot` / `jasmin-diff`
  for deterministic `$Box` ordering.
- No new dependency.

## Known Limits (Document in `docs/not-covered.md`)

- Inner lists (`a = b = [[1]]; a[0].append(2)`): inner lists are stored as
  arrays (pre-documented in `list-iadd-inplace`).
- Growing a `list[T]` parameter: tracked in `list-param-alias` (#42).
- Chained module-level or class-body `Assign` statements (unsupported
  module/class declaration forms today).

## Git Pin Points
- goal created: `d15107e`
- goal first verification passed: `b12cdbb`
- goal last verification passed: `b12cdbb`
