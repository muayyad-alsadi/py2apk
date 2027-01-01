# Plan: Fix runtime None slice bounds (a[:n] where n is int | None)

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests

- [ ] Claim the goal lock, run `sila prime` and `sila recall`, and take
      a `PYTHONHASHSEED=0 just jasmin-snapshot`.
- [ ] Add `tests/idioms/optional_slice_bounds.py` covering `xs[:n]`,
      `xs[n:]`, `xs[::s]`, `xs[:n] = rhs`, `del xs[:n]`, and `s[:n]` on
      `str`, `list`, and `bytes` for both `None` and `int` values.

## Phase 2 — Implementation

- [ ] Support `int | None` (boxed `Integer`) bounds in slice read,
      slice store, and slice delete emission in
      `Py2APK/compiler_j/collections.py` and `expr.py` with runtime
      `null -> omitted` checks.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff`, update `docs/covered.md`, run
      `just check`, `just lint`, targeted `just test`
      (`test_cli_compile_collections.py`, `test_pythonic_types.py`),
      and close via Sila.
