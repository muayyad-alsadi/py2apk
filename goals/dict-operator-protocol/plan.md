# Plan: Support unannotated empty dict merge and custom __or__/__ior__ operators

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests

- [ ] Claim the goal lock, run `sila prime` and `sila recall`, and take
      a `PYTHONHASHSEED=0 just jasmin-snapshot`.
- [ ] Add `tests/idioms/dict_operator_protocol.py` covering
      `a = {}; a |= {"k": 1}`, `a = {}; a |= pairs`, custom `__or__`,
      custom `__ior__`, and `|=` falling back to `__or__`.

## Phase 2 — Implementation

- [ ] Extend Pass 1 empty-dict inference in `Py2APK/compiler_j/infer.py`
      for alias-safe `|=` merges.
- [ ] Dispatch `|` and `|=` to user-defined `__or__` / `__ior__` in
      `Py2APK/compiler_j/expr.py` and `module.py`.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff`, update `docs/covered.md` and
      `docs/not-covered.md`, run `just check`, `just lint`, targeted
      `just test` (`test_cli_compile_collections.py`,
      `test_pythonic_types.py`), and close via Sila.
