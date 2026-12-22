# Plan: Property setter, in-place set operators, and slice assignment

Read [facts.md](facts.md) first. The Phase 1 architecture question is
resolved in `facts.md`: implement these forms in the Jasmin writer and
keep `_zip_call`, `_each_value`, and `_times_minus_one` in the writer.
Commit each phase by itself so every step stays reversible.

## Phase 1 — Baseline and failing tests

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `property setter`, `set operators`, and `slice`. Record each query
      and its match count. Run `ripwire . --impact=` for `_container_binop`,
      `_augmented_assign`, `lower_aug_assign`, `_property`,
      `_field_place`, `_classify_lists`, `_grown_fields`, and
      `_sequence_pair`.
- [ ] Run `just jasmin-snapshot` before any code edit so later phases
      can verify with `just jasmin-diff` that existing working forms do
      not regress (allowlisting only the intentional `|=` in-place fix).
- [ ] Add three separate idiom files (so one failing form does not mask
      the others; never rely on set iteration order):
      - `tests/idioms/typed_setters.py`: `@property` + `@v.setter` with
        `t.v = x`, `self.v = x` (including `__init__`), `t.v += x` (with
        side-effecting receiver proving single evaluation), chained
        `t.v = u.v = 5`, subclass setter, and cross-file setter.
      - `tests/idioms/typed_sets.py`: `a ^ b`, in-place `|=`, `&=`,
        `-=`, `^=` with aliases (`c = a`), `a ^= a`, parameters, fields
        (`t.s |= b`), `sorted(a | b)`, `sorted(a.union(b))`,
        `sorted(dict)`, and set methods (`symmetric_difference`,
        `issubset`, `issuperset`, `isdisjoint`, `*_update`).
      - `tests/idioms/typed_slices.py`: local list and field
        `items[0:2] = [9]` (shorter, longer, insert `[1:1]`, delete
        `[:2] = []`, negative/omitted/out-of-range bounds, `items[2:1] = [9]`,
        alias visibility `alias = items`, self-slice `items[0:2] = items`,
        and `del items[1:3]`).
- [ ] Add negative/rejection compile tests for: assigning to a read-only
      `@property` (both `t.v = 1` and `self.v = 1`), wrong setter value
      type, fixed-array slice length change (parameter array), stepped
      slice assignment (`items[::2] = [1]`), and `bytes` slice
      assignment (`tests/test_byte_slice.py:103` must stay rejected).

## Phase 2 — Silent bugs and in-place set operators

- [ ] Guard `lower_aug_assign` (`Py2APK/compiler_j/passes/statements.py:225`)
      and update `_augmented_assign` (`Py2APK/compiler_j/module.py:453`)
      so `|=`, `&=`, `-=`, and `^=` on sets mutate the `HashSet` in
      place (via `addAll`, `retainAll`, `removeAll`, and an xor-update helper) for
      names, fields, items, and parameters — preserving aliases and
      handling `a ^= a` safely.
- [ ] Add `a ^ b` (`set_either`) and set methods (`symmetric_difference`,
      `issubset`, `issuperset`, `isdisjoint`, `*_update`) in
      `Py2APK/stdlib/py2apk.py` and `Py2APK/compiler_j/containers.py`,
      then run `touch Py2APK/stdlib`.
- [ ] Update `_sequence_pair` (`Py2APK/compiler_j/collections.py:1011`)
      so `sorted(set)` (including `sorted(a | b)`, `sorted(a.union(b))`)
      and `sorted(dict)` convert to a list before sorting.

## Phase 3 — Property setters and read-only guard

- [ ] Accept `@<name>.setter` in `method_kind`, `indexer.py:405`,
      `types.py:47` (`LocalType.setters`), and `module.py:1148`. Keep
      getter and setter distinct (either distinct JVM descriptor `v()T`
      vs `v(T)V` if method tables support overloading, or mangled
      `$set$<name>` recorded in the index so cross-file callers see it).
- [ ] Stop field inference from creating a hidden field when the class
      or any base class defines a `@property` of that name (fixes the
      silent `self.v = 7` bug).
- [ ] Reuse `_property` (`calls.py:1171`) on attribute stores (`t.v = x`,
      `self.v = x` in `_field_place`, `_held_number`, and `t.v += x`
      with single receiver evaluation). Raise `property 'v' has no
      setter` at the user's line when assigning to a read-only property.

## Phase 4 — Slice assignment and slice deletion

- [ ] Mark slice-assigned local lists and list fields as grown in
      `_changed_names` / `_classify_lists` (`collections.py:775`) and
      `_grown_fields` (`infer.py:590`), so local `items = [1, 2, 3]`
      compiles as `ArrayList`.
- [ ] Add the in-place slice-assignment helper in
      `Py2APK/stdlib/py2apk.py` (reusing `slice_start` and `slice_stop`,
      copying the RHS first for self-slice safety), then run
      `touch Py2APK/stdlib`.
- [ ] Lower `del items[i:j]` to `items[i:j] = []` in
      `lower_del_subscript` (or the writer). Reject stepped slice
      assignment (`step != None`), `bytes`, and fixed arrays with clear
      errors at the user's line. Update
      `tests/test_cli_compile_collections.py:274` to match the new
      behavior while keeping `tests/test_byte_slice.py:103` rejected.

## Phase 5 — Verification

- [ ] Run `just jasmin-diff` and verify only expected changes appear
      (record intentional `|=` diffs in `evidence.md`).
- [ ] Update `docs/covered.md` and `docs/not-covered.md` (including
      removing the stale `|`, `&`, `-` claim at `docs/not-covered.md:101`).
      Run `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and
      violation delta. Write `goals/typed-rewrites/evidence.md` with
      `Verdict: PASS` on its own line, the documented departure from the
      `AGENTS.md` processor guideline (and why `_zip_call`, `_each_value`,
      `_times_minus_one` stay in the writer), and a `sila/memory-writes/v1`
      block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 6 — Closure

- [ ] Check all completed tasks in `goals/typed-rewrites/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/typed-rewrites/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify typed-rewrites --evidence=goals/typed-rewrites/evidence.md`,
      or `sila goals audit typed-rewrites`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
