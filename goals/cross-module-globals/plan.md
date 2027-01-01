# Plan: Support cross-module mutable globals

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests

- [ ] Claim the goal lock, run `sila prime` and `sila recall`, and take
      a `PYTHONHASHSEED=0 just jasmin-snapshot`.
- [ ] Add multi-module JVM-vs-CPython tests covering `other.count += 1`,
      `from other import count; global count; count = 1` (CPython local
      rebind), and cross-module reads after mutation; update
      `tests/test_ast_passes.py:447`.

## Phase 2 — Implementation

- [ ] Export mutable global box metadata in `Py2APK/compiler_j/indexer.py`
      and resolve cross-module reads/writes in `module.py` and
      `passes/closures.py` matching CPython scoping rules.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff`, update `docs/covered.md` and
      `docs/not-covered.md`, run `just check`, `just lint`, targeted
      `just test` (`test_ast_passes.py`, `test_cli_compile_module.py`),
      and close via Sila.
