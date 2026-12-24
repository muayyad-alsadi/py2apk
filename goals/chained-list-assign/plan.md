# Plan: Fix chained assignment of mutable containers (`a = b = [1]`, `[]`, `{}`, `set()`)

Read [facts.md](facts.md) first. Do not run in parallel with
`list-param-alias` (#42).

## Phase 1 — Baseline and tests first

- [x] Claim the goal lock (`sila goals claim chained-list-assign`), run
      `sila prime` and record the time. Run `sila recall` for
      `chained assignment`, `ArrayList`, and empty list hints. Run
      `ripwire . --impact=` with `--format=lines --limit=20` on
      `_chained_assign`, `_note_list_target`, `_hint_locals`,
      `_grown_fields`, and `_conditional`.
- [x] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before editing compiler
      files.
- [x] Add `tests/idioms/chained_list_assign.py` covering:
      - `a = b = [1]` with `append`, `+=`, `*=`, `del`, slice assignment,
        `sort`, `extend`, `pop`, `is` identity, rebinding one name, 3+
        targets (`a = b = c = [1]`), and `xs = [1]; a = b = xs; b.append(2)`
      - chained empty containers: `a = b = []; b.append(1)`,
        `a = b = {}; b["k"] = 1`, `a = b = set(); b.add(1)`
      - fields & attributes: `self.p = self.q = [1]`, `self.p = self.q = []`,
        `a = t.items = [1]`, `t.items = u.items = [1]`, `self.p = x; self.q = x`
      - `a = (b := [1]); a.append(2)`, `a = [1] if c else [2]; a.append(3)`,
        `if`/`else` branch chains, loops, `try`, `(a, b) = c = [1, 2]`,
        nested `def` / `nonlocal` / `lambda` captures, `async`, generators
      - regression guards: `a = b = 3`, `a = b = None`, tuple, `bytes`,
        `str`, `a = b = [1]; a[0] = 5`, and single-evaluation side-effect
        order (`a = b = make_list()`).
      Confirm it fails on current JVM.
- [x] Add unit tests in `tests/test_writer_scans.py` (chained `FunctionFacts`
      origins/mutations), `tests/test_ast_passes.py` (processor order and
      idempotence), and `tests/test_cli_compile_collections.py` (rejecting
      conflicting empty-list element types and `a = d['k'] = [1]` /
      `d['k'] = a; a.append(2)`).

## Phase 2 — Implement Pass-2 lowering and alias/hint/field fixes

- [x] Add a Pass-2 `chained_assign` processor in
      `Py2APK/compiler_j/passes/statements.py` (registered in
      `passes/__init__.py` before `closures_nested` and `function_facts`):
      inside functions, lower non-constant `a = b = v` to
      `$chain = v; a = $chain; b = $chain` (leaving constants untouched).
- [x] In `Py2APK/compiler_j/passes/facts.py` (`_note_list_target` at
      `Py2APK/compiler_j/passes/facts.py:151`): merge alias groups across
      `if`/`else` branches instead of overwriting origins, and treat
      `a = (b := v)` as an alias of `b`.
- [x] In `Py2APK/compiler_j/hints.py` (`_hint_locals` at
      `Py2APK/compiler_j/hints.py:32`): propagate empty-container hints
      (`[]`, `{}`, `set()`) across alias origins and from typed fields,
      rejecting conflicting inferred element types.
- [x] In `Py2APK/compiler_j/infer.py` (`_grown_fields` at
      `Py2APK/compiler_j/infer.py:1140`): link fields that share a value
      (`self.p = self.q = v` and `self.p = x; self.q = x`) and infer all
      fields for `self.p = self.q = []`.
- [x] In `Py2APK/compiler_j/expr.py` (`_conditional` at
      `Py2APK/compiler_j/expr.py:476`): clear `list_sink` so
      `a = [1] if c else [2]; a.append(3)` compiles cleanly without
      VerifyError.
- [x] Refuse `a = d['k'] = [1]` and `d['k'] = a; a.append(2)` followed by
      growth with a clear compile error (instead of silent wrong output).

## Phase 3 — Verification and closure

- [x] Run `PYTHONHASHSEED=0 just jasmin-diff`, explain expected diffs in
      `evidence.md`, and delete `.py2apk/jasmin-baseline.json`.
- [x] Update `docs/covered.md`, `docs/not-covered.md`, and
      `docs/ast-passes.md`; run `ripwire . --doc-drift --legend=dict` (zero
      new drift).
- [x] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_ast_passes.py tests/test_writer_scans.py tests/test_cli_compile_collections.py`,
      and `ripwire . --quality-delta --format=lines`. Do not run
      `just full-test`.
- [x] Run cleanup (`sila clean --repo --dry-run` clean, no leftover temp
      files).
- [x] Record a `sila case` or `lesson`, run `sila facts verify`, write
      `goals/chained-list-assign/evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`), before/after table, and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under `fix:`
      with `(goals/chained-list-assign/goal.md)`, certify via
      `sila goals certify`, reconcile `sila goals`, and verify
      `sila goals --json` reports `implemented`, `verified`, and
      `unverified_count: 0`.
