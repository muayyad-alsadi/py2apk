# Plan: Preserve aliasing when passing lists to mutating `list[T]` parameters

Read [facts.md](facts.md) first. Run `chained-list-assign` (#41) before this
goal.

## Phase 1 — Baseline and tests first

- [x] Claim the goal lock (`sila goals claim list-param-alias`), run
      `sila prime` and record the time. Run `sila recall` for `ArrayList`,
      `list parameter`, and `toArray`. Run `ripwire . --impact=` with
      `--format=lines --limit=20` on `_fit_list`, `_compatible`,
      `_classify_lists`, `_accepts_list_array`, `_signature_for_call`,
      `_build_callable_signature`, `_index_callable_params`,
      `_function_interface`, and `_normalize_param_type`.
- [x] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before editing compiler
      files.
- [x] Add `tests/idioms/list_param_alias.py` covering every probe case:
      - `xs[0] = 9`, `xs[0] += 1`, `append`, `extend`, `insert`, `pop`,
        `remove`, `clear`, `sort`, `reverse`, `del`, slice store, `+=`, `*=`
      - un-grown literal `xs = [0]; m(xs)`, `m(xs, xs)` (`is` + writes),
        kwargs, `*xs`, 2-hop forwarding (`outer -> inner`), stored field
        (`self.v = v`), returned parameter, nested `def` / closure, Python
        subclass override, `async`, generator, `Callable`, and temporary
        Java array (`"a,b".split(",")`)
      - regression guards: read-only `[T` param, `def main(args: list[str])`,
        nested `xs[0][0] = 9`, `dict` param.
      Confirm it fails today.
- [x] Add cross-module, 3-module transitive, override-family, Java-override
      (`[T` preserved), named-Java-array rejection, and same-name overload
      rejection tests in `tests/test_list_param_alias.py`, plus an
      incremental rebuild test in `tests/test_cli_compile_command.py` (add
      `xs.append(1)` to callee body only -> caller recompiles).

## Phase 2 — Implement Pass-1 `$grown[T]` promotion

- [x] Collect per-parameter facts in `Py2APK/compiler_j/passes/facts.py`
      (mutated, aliased, stored, returned, captured, yielded, `is`-compared,
      passed on).
- [x] Compute promoted parameter kinds to a fixed point over project + stdlib
      in `Py2APK/compiler_j/infer.py` (including call edges, class fields,
      Python override families, and `list[T]` returns; exempting `main` and
      Java/Android overrides). Share the single result in both
      `_build_callable_signature` (`Py2APK/compiler_j/module.py:212`) and
      `_index_callable_params` (`Py2APK/compiler_j/indexer.py:225`).
- [x] Update `_compatible` (`Py2APK/compiler_j/base.py:491`),
      `_classify_lists` (`Py2APK/compiler_j/collections.py:960`),
      `_accepts_list_array` (`Py2APK/compiler_j/collections.py:1047`), and
      `_signature_for_call` (`Py2APK/compiler_j/calls.py:1782`) so caller
      lists become growable across plain calls, constructors, keywords,
      `*args`, and fields (preventing the reverse copy bug), while rejecting
      named real Java arrays passed to mutating parameters.
- [x] Preserve `$grown[T]` in `_normalize_param_type`
      (`Py2APK/compiler_j/passes/closures.py:29`); standardize `Callable`
      list params on `ArrayList` with an adapter for `[T` functions.
- [x] Include computed parameter kinds in `_function_interface`
      (`Py2APK/cli_compile.py:293`) so incremental builds recompile callers.
- [x] Verify `Py2APK/stdlib/bisect.py` (`insort_left`) keeps its `hi`
      contract and run `touch Py2APK/stdlib` if edited.

## Phase 3 — Verification and closure

- [x] Run `PYTHONHASHSEED=0 just jasmin-diff` (confirm read-only `list[T]`
      functions do not change; explain expected diffs) and delete
      `.py2apk/jasmin-baseline.json`.
- [x] Update `docs/covered.md` (including `+=` text) and `docs/not-covered.md`
      (both old list-param caveats, keeping the `groups["a"].append(1)` note)
      and `docs/ast-passes.md`; run `ripwire . --doc-drift --legend=dict`
      (zero new drift).
- [x] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_list_param_alias.py tests/test_writer_scans.py tests/test_ast_passes.py tests/test_cli_compile_calls.py tests/test_cli_compile_collections.py tests/test_cli_compile_command.py tests/test_templates_compile.py`,
      and `ripwire . --quality-delta --format=lines`. Do not run
      `just full-test`.
- [x] Run cleanup (`sila clean --repo --dry-run` clean, no leftover temp
      files).
- [x] Record a `sila case` or `lesson`, run `sila facts verify`, write
      `goals/list-param-alias/evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`) and standalone `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `fix:` with
      `(goals/list-param-alias/goal.md)`, certify via `sila goals certify`,
      reconcile `sila goals`, and verify `sila goals --json` reports
      `implemented`, `verified`, and `unverified_count: 0`.
