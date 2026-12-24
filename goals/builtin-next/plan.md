# Plan: Support `next()`, `iter()`, and PEP 479 generator exhaustion

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock (`sila goals claim builtin-next`), run `sila prime`
      and record the time. Run `sila recall` for `next`, `iter`, `next_or`,
      and `StopIteration`. Run `ripwire . --impact=` with
      `--format=lines --limit=20` on `_compile_generator_body`,
      `_note_iterator`, `_emit_anext_default`, and `_call_builtin_or_name`.
- [ ] Run `just jasmin-snapshot` before editing compiler files.
- [ ] Add `tests/idioms/builtin_next.py` covering:
      - `next(it)` on sync generator, empty generator, exhausted generator
        after `for` or `close()`, generator expression
        `next((x for x in xs if x > 2), -1)`, `itertools.islice`/`count`,
        `re.finditer`, and `Iterator[T]` parameters (`int`, `str`, class)
      - two iterators of different types (`Iterator[int]` and
        `Iterator[str]`) in the same function
      - `next(it, default)` with primitive, object, `None` (`int | None`,
        `str | None`), widened (`int` + `float`), yielded `None`, eager
        `default` side-effect order (`next(it, side_effect())`), repeated
        exhausted calls, and statement-form `next(it)`
      - PEP 479 (`yield next(empty)` raises `RuntimeError`; `KeyError` from
        generator propagates through `next(g, default)`)
      - `iter(list)`, `iter(set)`, `iter(dict)`, `iter(str)`, `iter(tuple)`,
        `iter(range(...))`, `iter(it)` (idempotent), `iter(obj)` (`__iter__`),
        and `iter(callable, sentinel)`
      - `next` and `iter` inside `lambda`, unannotated `x = next(g)`,
        `self.x = next(g)`, `print(next(g), next(g))`, and local/function
        shadowing (`def next(...)`).
- [ ] Add table-driven unit tests in `tests/test_builtin_next.py` for valid
      lowering and source-line rejections: 0 or >2 args, keyword args,
      starred args, `next([1, 2])`, `next(42)`, async generator argument,
      incompatible default type, and `iter()` invalid arity/non-iterable.
      Confirm tests fail today with `just test tests/test_pythonic_types.py tests/test_builtin_next.py`.

## Phase 2 — Implement `next()`, `iter()`, and fixes

- [ ] Fix `_note_iterator` (`Py2APK/compiler_j/loops.py:329`) and iterator
      element resolution so `java/util/Iterator` reads `_items_of(descriptor)`
      and `generator_elements` is used only for generated classes (fixing
      `it.next()` too).
- [ ] Enforce PEP 479 in `_compile_generator_body`
      (`Py2APK/compiler_j/generators.py:1025`): catch `NoSuchElementException`
      escaping user body (not `_emit_generator_stop`), set `$state = -1`, and
      raise `RuntimeError("generator raised StopIteration")` (check async
      generators too). Verify `next(closed_gen, d)` returns `d` cleanly.
- [ ] Add `next()` to `_BUILTINS` in `Py2APK/compiler_j/builtins.py` (and
      `calls.py` if needed): 1-arg `Iterator.next()`, 2-arg `py2apk.next_or`
      with eager argument evaluation, shared default type unification
      (including boxed `T | None` and numeric widening), and reuse the
      helper in `_emit_anext_default` (`Py2APK/compiler_j/async_await.py:425`).
- [ ] Add `iter(x)` and `iter(callable, sentinel)` as a pass processor in
      `Py2APK/compiler_j/passes/calls.py` / `passes/__init__.py` (per
      `docs/ast-passes.md`), plus idempotence tests in
      `tests/test_ast_passes.py`.
- [ ] Update `_call_builtin_or_name` (`Py2APK/compiler_j/infer.py:475`) for
      `next` and `iter`, and add `"next"` and `"iter"` to `_BUILTIN_CALLS` in
      `Py2APK/compiler_j/lambdas.py`. Run `touch Py2APK/stdlib` if
      `Py2APK/stdlib/` was edited.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff`, verify only expected diffs appear, and delete
      `.py2apk/jasmin-baseline.json`.
- [ ] Update `docs/covered.md` (make `next(it)` primary alongside `it.next()`,
      document `iter()`), `docs/not-covered.md`, and `docs/ast-passes.md`;
      run `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`, `just test tests/test_pythonic_types.py tests/test_builtin_next.py tests/test_cli_compile_generator.py tests/test_async_generators.py tests/test_ast_passes.py`,
      and `ripwire . --quality-delta --format=lines`. Do not run
      `just full-test`.
- [ ] Run cleanup (`sila clean --repo --dry-run` clean, no leftover temp
      files).
- [ ] Record a `sila case` grounded to `builtins.py` and `passes/calls.py`,
      run `sila facts verify`, write `goals/builtin-next/evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under `feat:`
      with `(goals/builtin-next/goal.md)`, certify via `sila goals certify`,
      reconcile `sila goals`, and verify `sila goals --json` reports
      `implemented`, `verified`, and `unverified_count: 0`.
