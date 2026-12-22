# Plan: Untyped function scans move to pass 2

Read [facts.md](facts.md) first. Both prerequisites (`ast-passes` and
`generator-try-except`) are complete. Commit each phase by itself with
`(goals/writer-scans/goal.md)`.

## Phase 1 — Fix baseline check and collect reference

- [x] Run `sila prime` and record the time. Run `sila recall` for
      `mutable_lists`, `local_hints`, and `non_final_locals`. Record each
      query and its match count. Run `ripwire . --impact=` for
      `_non_final_names`, `_classify_lists`, `_hint_locals`,
      `_note_list_assignments`, `_note_list_uses`, and `_unclear_names`.
- [x] Fix `jasmin-snapshot` and `jasmin-diff` in `justfile:23` and
      `justfile:82` to prepend `"."` to `sys.path` and print
      `Py2APK.__file__` so both always run against the working tree, not
      `site-packages`. Run `just jasmin-snapshot`, and verify the check
      can detect a real diff (mutate one scan temporarily and confirm
      `just jasmin-diff` fails, then revert).
- [x] Add `tests/test_writer_scans.py` with tests for refused programs
      that snapshots do not cover (e.g. a lambda capturing a reassigned
      local), plus a helper to inspect attached function facts.

## Phase 2 — Move `_non_final_names` to pass 2

- [x] Add `Py2APK/compiler_j/passes/facts.py` with a frozen dataclass
      for function facts, a typed accessor helper, and the
      `function_facts` processor (registered last in
      `passes/__init__.py`, checking `isinstance(node, ast.AsyncFunctionDef)`
      rather than `ctx.in_async_function`). Start with non-final names.
- [x] Update the writer to read non-final names from the attached facts
      (raising a clear internal error if facts are missing, e.g. under
      `processor_off`). Remove `non_final_locals` from `base.py` and all
      save/restore sites (`module.py:1691`, `async_await.py:740`,
      `generators.py:650`, `generators.py:839`). Confirm
      `ripwire . --grep="non_final_locals"` has zero hits in `Py2APK/`.
- [x] Add tests in `tests/test_ast_passes.py` and
      `tests/test_writer_scans.py`: registration-order guard asserting
      `function_facts` is last, double-pass idempotence comparing
      attached facts, `processor_off("function_facts")` behavior, and
      per-function isolation. Run `just jasmin-diff`, `just check`, and
      `just lint`.

## Phase 3 — Move untyped list scans and replace `field_list_ids`

- [x] Move `_note_list_assignments` and `_note_list_uses` into
      `function_facts` in `passes/facts.py`. Mark inline field list
      literals (`self.x = [...]`) directly on the `ast.List` node so
      `field_list_ids` (`id(node)` set) is no longer needed.
- [x] Keep `_accepts_list_array` in `collections.py` reading the
      untyped list facts from the function node. Remove `field_list_ids`
      from `base.py` and all save/restore sites (`async_await.py:740`,
      `generators.py:650`, `generators.py:839`). Confirm
      `ripwire . --grep="field_list_ids"` has zero hits in `Py2APK/`.
- [x] Keep `_hint_locals` wired cleanly (either called from
      `_classify_lists` or directly at its three callers) and verify
      `hints.py` still passes for `x = []; x.append(1)` and
      `x = None; x = 0`. Run `just jasmin-diff`, `just check`, and
      `just lint`.

## Phase 4 — Move `_unclear_names` and unify per-body writer state

- [x] Move `_unclear_names` into the function-facts processor in `passes/facts.py`.
      Keep `_walk_types` in `hints.py` reading the untyped unclear names
      from the function node (document in `evidence.md` why `_walk_types`
      and `_accepts_list_array` stay in the writer).
- [x] Pack the remaining per-body typed writer state (`mutable_lists`
      and `local_hints`) into one per-body state object on `_Compiler`,
      so save/restore is a single swap in `module.py`, `generators.py`,
      `_context_body`, and `async_await.py` — fixing the missing
      `local_hints` save/restore in `async_await.py:740`. Add a
      regression test for async `local_hints` isolation.
- [x] Run `just jasmin-diff`, `just check`, and `just lint`.

## Phase 5 — Fix the five scan bugs (separate `fix:` commit)

Start only after Phases 2–4 pass with zero `just jasmin-diff` changes.

- [x] Extend the untyped list assignment scan to descend into `try`,
      `with`, `async with`, `async for`, and `match` bodies.
- [x] Call `_classify_lists` (and `_hint_locals`) in `_context_body` so
      `@contextmanager` bodies support `append`, `items = []`, and
      `x = None; x = "a"`.
- [x] Add idiom tests covering all five fixed cases (list in `try` +
      `append`, list in `with` + `append`, `append` / `items = []` /
      `x = None; x = "a"` in `@contextmanager`) and verify existing 218+
      snapshots show zero diff.

## Phase 6 — Verification

- [x] Update `docs/ast-passes.md`: document `function_facts`, that it
      must stay last, which facts live on the function node (vs
      `ast.unparse`), and clarify Rule 1 that a function-level processor
      may walk its own function subtree. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [x] Run `just check`, `just lint`, targeted tests, then the full test
      suite (`python3 -m unittest discover -s tests -v`; if it exceeds 5
      minutes, record the duration for `sila gate`), and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [x] Record a `sila case` for the untyped-facts / per-body-writer-state
      split (and a `lesson` for the `justfile` `sys.path` bug). Run
      `sila facts verify`, and write `goals/writer-scans/evidence.md`
      with `Verdict: PASS` on its own line and a `sila/memory-writes/v1`
      block.
- [x] Remove `.py2apk/jasmin-baseline.json` and any temp files. Verify
      `sila clean --repo --dry-run` reports nothing from this goal. Run
      `sila handoff "<summary>" --open="..."` and record the ID.

## Phase 7 — Closure

- [x] Check all completed tasks in `goals/writer-scans/plan.md`.
- [x] Run `sila gate` before the final commit.
- [x] Commit with `(goals/writer-scans/goal.md)` (`refactor:` for Phases
      1–4, `fix:` for Phase 5).
- [x] Certify: `sila goals certify writer-scans --evidence=goals/writer-scans/evidence.md`,
      or `sila goals audit writer-scans`.
- [x] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
