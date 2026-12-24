# Facts: Support set comparison operators `<=`, `<`, `>=`, `>`

## Measured

2026-12-24, commit `ea2e340` (44 JVM vs CPython probes during multi-model
critique):
- `a <= b`, `a < b`, `a >= b`, `a > b` on typed sets fail with
  `an order needs two numbers or two str`.
- `d.keys() <= s` fails with the same error (while `d.keys() == s` works).
- `x <= y` with one or both sides typed `object` compiles, then crashes at
  runtime with `ClassCastException: a number is needed, not {1}`.
- `a > set()`, `a == set()`, and `set() < {1}` fail with
  `unsupported builtin set`.
- `a.issuperset(set())` and `a.issubset(b)` already work (`set_issubset` at
  `Py2APK/stdlib/py2apk.py:367`).

## Current State

- Five functions in `Py2APK/compiler_j/compare.py` participate in set
  ordering:
  - `_check_compare_link` (`Py2APK/compiler_j/compare.py:174`): rejects sets
    for `<`, `<=`, `>`, `>=`.
  - `_ordered_jump` (`Py2APK/compiler_j/compare.py:279`): emits 3-way `int`
    branch ops and calls `order` (`Py2APK/stdlib/py2apk.py:478`) for
    `_OBJECT`.
  - `_chained_compare_jump` (`Py2APK/compiler_j/compare.py:479`): emits
    chained comparisons.
  - `_compare_link_jump` (`Py2APK/compiler_j/compare.py:504`): dispatches
    each link in a chain.
  - `_comparison_operands` (`Py2APK/compiler_j/compare.py:561`): pushes
    comparison operands (fails on inline `set()`).
- `order` (`Py2APK/stdlib/py2apk.py:478`) returns a 3-way `int` that cannot
  represent partial orders (`{1, 2}` vs `{2, 3}` must return `False` for all
  four operators).

## Constraints

- Accept both `_HASH_SET` and `Ljava/util/Set;` (covering `dict.keys()` and
  `dict.items()`), plus inline `set()` operands (including `== set()` and
  `!= set()`).
- Do NOT negate the opposite operator (`not (a > b)` is not `a <= b` for
  sets). Emit `ifeq {label}` and `return` early in `_ordered_jump`.
- Evaluate operands left to right, once each; use JVM `swap` on the stack for
  `>=` / `>` (never swap AST nodes).
- Chained comparisons (`a < b <= c`, `a < b == c`, `a == b <= c`) evaluate
  each operand once and short-circuit on the first false link.
- Support untyped `object` set comparisons via a boolean helper that handles
  `Set` vs `Set` (raising `ClassCastException` if only one side is a `Set`)
  and delegates other types to `order`.
- Reject `set < int`, `set < list`, `d.values() < s`, and mismatched numeric
  set element types (`set[int] <= set[float]`) with a clear compile error
  (`an order needs two numbers, two str, or two sets`).
- Run `touch Py2APK/stdlib` after editing `Py2APK/stdlib/py2apk.py`.
- Departure from `AGENTS.md` Pass-2 processor `SHOULD`: stays in
  `Py2APK/compiler_j/compare.py` because dispatch depends on resolved types;
  record this in `evidence.md`.
- No new dependency.

## Known Limits (Document in `docs/not-covered.md`)

- `frozenset` operands (pre-documented prerequisite: `frozenset` type in
  `ROADMAP.md`).
- `{1} == {1.0}` and mixed numeric element types inside `object` sets.

## Git Pin Points
- goal created: `98ca567`
- goal first verification passed: `b12cdbb`
- goal last verification passed: `b12cdbb`
