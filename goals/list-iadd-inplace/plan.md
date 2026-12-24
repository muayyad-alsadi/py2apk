# Plan: Mutate lists in place for `a += b` and `a *= n` instead of rebinding

Read [facts.md](facts.md) first.

## Phase 1 — Reproduce and baseline

- [x] Run `sila prime` and record the time. Run `sila recall` for
      `augmented assign` and `list +=`. Run `ripwire . --impact=` for
      `_augmented_assign`, `_place_augmented_assign`, `is_aug_assign`,
      `lower_aug_assign`, and `_ClosureRewriter._rewrite_stmt`.
- [x] Run `just jasmin-snapshot`.
- [x] Add `tests/idioms/list_iadd.py` (confirm JVM output differs from
      CPython today) covering:
      - `b = a; a += [2]`, `b = a; b += [2]`, `a += a`, `a += []`,
        `a += (3, 4)`, `a += range(2)`, `a = []; a += range(2)`.
      - `b = a; a *= 2`, `a *= 1`, `a *= 0`, `a *= -1`.
      - Fields (class-annotated, `__init__`-annotated
        `self.items: list[int] = [1]`, inferred, dataclass, local alias
        `b = t.items; b.append(2)`, side-effecting
        `get_box().items += [2]`), subscript `xs[0] += [2]`, and
        `nonlocal` list `+=` / set `|=`.
      - Regression guards that MUST still rebind: tuples (`a = (1, 2);
        b = a; a += (3,)`), `bytes` (`b += b"x"`), `str`, numbers,
        properties, `a = a + b`, and `await` on RHS.
- [x] Add table-driven bytecode tests in
      `tests/test_cli_compile_collections.py` asserting `addAll` /
      in-place repeat on growable lists and `list_concat` / rebind on
      tuples and `a = a + b`.

## Phase 2 — In-place list `+=` and `*=`

- [x] Mark tuple values (literal, `tuple[...]` annotation, tuple call
      result) so `+=` / `*=` never converts a tuple into an `ArrayList`
      and always rebinds. Verify `_changed_names` (`passes/facts.py:229`)
      and `_grown_fields` (`infer.py:902`) cover list `+=` / `*=`
      targets, and update `hints.py:97` for `a = []; a += range(2)`.
      Fix annotated `__init__` list field handling (`self.items: list[int] = [1]`)
      and local-alias growth propagation (`b = t.items; b.append(2)`) in
      `collections.py`, `hints.py`, and `passes/facts.py`.
- [x] In `Py2APK/compiler_j/passes/statements.py:218` (`is_aug_assign`),
      skip `ast.Add` and `ast.Mult` for `Attribute` and `Subscript`
      targets so they reach `_place_augmented_assign`.
- [x] In `Py2APK/compiler_j/passes/closures.py:1258` and `:1823`, emit
      `ast.AugAssign` on the box attribute/subscript instead of
      `Assign(BinOp)` (fixing `nonlocal` lists and sets).
- [x] In `Py2APK/compiler_j/module.py` (`_augmented_assign` and
      `_place_augmented_assign`) and `containers.py`:
      - Use `_list_element(...)` (excluding `[B` `bytes` and tuples) to
        mutate growable `ArrayList`s in place via `_emit_collection` +
        `addAll` (and make `extend([])` / `a += []` a clean no-op).
      - Add `list_irepeat` helper in `Py2APK/stdlib/py2apk.py` (snapshot
        copy + `n <= 0` clear), run `touch Py2APK/stdlib`, and wire `*=`
        on growable lists.
      - For fields/subscripts, evaluate receiver and index once, mutate
        the loaded list, and store back.

## Phase 3 — Verification and closure

- [x] Run `just jasmin-diff` (verify `x += 1`, `s += "a"`, `b += b"x"`,
      and `s |= {1}` are unchanged; document expected field/item `+=`
      diffs), `just check`, `just lint`, full tests, and
      `ripwire . --quality-delta --legend=compact`.
- [x] Update `docs/covered.md:174` and `docs/not-covered.md` (noting
      `list[T]` parameter rebind until `list-param-alias` and
      `a += (len(a) for ...)` limit). Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [x] Record a `sila lesson` / `case`, run `sila facts verify`, write
      `goals/list-iadd-inplace/evidence.md` with `Verdict: PASS` and
      `sila/memory-writes/v1`.
- [x] Remove `.py2apk/jasmin-baseline.json` and temp files; verify
      `sila clean --repo --dry-run` is clean; run `sila handoff` and
      record the ID.
- [x] Check all tasks in `plan.md`, run `sila gate`, commit with
      `(goals/list-iadd-inplace/goal.md)` under `fix:`, certify via
      `sila goals certify`, and reconcile `sila goals`.
