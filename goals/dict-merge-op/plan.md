# Plan: Support dict merge operators `d1 | d2` and `d1 |= d2`

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [x] Run `sila prime` and record the time. Run `sila recall` for `dict merge`
      and `putAll`. Run `ripwire . --impact=_container_binop`,
      `--impact=_set_augmented_assign`, `--impact=_place_augmented_assign`,
      `--impact=_binop`, and `--impact=_ClosureRewriter._rewrite_stmt` with
      `--legend=compact`.
- [x] Run `just jasmin-snapshot` before editing compiler files.
- [x] Add `tests/idioms/dict_merge.py` covering:
      - `d1 | d2` and `d2 | d1` key order, `a | b | c`, originals unchanged,
        and `{**a, **b}` parity
      - `a | {}`, `{} | a`, and `d |= {}`
      - mixed value types (`dict[str, int] | dict[str, str]` ->
        `dict[str, object]`) and `self.d = a | b` inferred field
      - `d1 |= d2` alias visibility for local, parameter, field (`t.d |= x`),
        subscript (`rows[k()] |= x`), `d1 |= d1`, and `nonlocal` dict
      - single evaluation of `get_recv().d |= rhs` and `rows[idx()] |= rhs`,
        plus generator and `await` RHS
      - `@property` with setter (including copy-returning getter) for dict
        `|=` and set `|=`
      - runtime `object | object` merge on dicts and sets (including values
        from `json.loads`)
      Confirm it fails today.
- [x] Add table-driven tests in `tests/test_cli_compile_collections.py`:
      - verify `|=` emits `Map/putAll` with no rebind on non-property targets
      - verify clear compile errors for `a & b`, `a - b`, `a ^ b`, `a | 3`,
        `3 | a`, mixed key types, incompatible `d |= rhs` value types, and
        read-only `@property` targets on `|=`.

## Phase 2 — Implement dict merge and in-place update

- [x] Guard empty dict operands on the left of `|` using `_operand_type` in:
      - `_yield_or_add` (`Py2APK/compiler_j/expr.py:337`)
      - `_type_of_binop` (`Py2APK/compiler_j/expr.py:500`)
- [x] Wire `ast.BitOr` for maps (`_is_map`, including `{}` on either side) in
      `_container_binop` (`Py2APK/compiler_j/containers.py:631`) by delegating
      to `ast.Dict([None, None], [left, right])` (or copying the non-empty
      side for `{}`), and emit clear compile errors for unsupported dict
      operators or non-dict operands.
- [x] Verify `is_aug_assign` (`Py2APK/compiler_j/passes/statements.py:218`)
      passes `|=` through unchanged. Extend `_set_augmented_assign`
      (`Py2APK/compiler_j/module.py:467`, rename to reflect sets and dicts)
      and add an in-place map branch in `_place_augmented_assign`
      (`Py2APK/compiler_j/module.py:497`) so `Name`, `Attribute`, and
      `Subscript` targets evaluate receiver/index once and emit `Map/putAll`
      without rebinding.
- [x] If `list-iadd-inplace` (#38) has not already updated
      `Py2APK/compiler_j/passes/closures.py:1258` and `:1823`, preserve
      in-place `AugAssign` on boxed `nonlocal`/`global` container targets;
      otherwise add tests only.
- [x] Teach Pass 1 `_binop` (`Py2APK/compiler_j/infer.py:205`) and `_dict`
      (`Py2APK/compiler_j/infer.py:239`) to join dict types (and `set | set`)
      so inferred fields like `self.d = a | b` compile.
- [x] Detect `@property` targets in `_place_augmented_assign`
      (`Py2APK/compiler_j/module.py:497`) and `Py2APK/compiler_j/places.py`,
      reject read-only properties at compile time, and store the mutated
      container back through the setter while evaluating the receiver once
      (covering both dicts and sets).
- [x] Add runtime `Map` / `Set` `|` dispatch in `Py2APK/stdlib/py2apk.py`
      (then `touch Py2APK/stdlib`) and wire `object | object` in
      `Py2APK/compiler_j/containers.py`.

## Phase 3 — Verification and closure

- [x] Run `just jasmin-diff` (only expected `nonlocal` set/dict changes may
      appear), then delete `.py2apk/jasmin-baseline.json`.
- [x] Update `docs/covered.md` (dict `|` and `|=` semantics and `a += b`
      in-place note) and `docs/not-covered.md` (non-goals from `facts.md`);
      run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [x] Run `just check`, `just lint`, `python3 -m unittest discover -s tests -v`,
      and `ripwire . --quality-delta --legend=compact`.
- [x] Run cleanup (`sila clean --repo --dry-run` clean, no leftover
      `.py2apk/jasmin-baseline.json` or temp files).
- [x] Record a `sila memo` or `case`, run `sila facts verify`, write
      `goals/dict-merge-op/evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`) and standalone `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `feat:` with
      `(goals/dict-merge-op/goal.md)`, certify via `sila goals certify`, and
      reconcile `sila goals`.
