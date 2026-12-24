# Plan: Match CPython `print()` evaluation order and keywords

Read [facts.md](facts.md) first. Do not run in parallel with
`math-special-floats` (#32).

## Phase 1 — Baseline and tests first

- [x] Run `sila prime` and record the time. Run `sila recall` for `print`
      evaluation order, `System.out`, and `lower_spread_print`. Run
      `ripwire . --impact=` with `--format=lines --limit=20` on
      `_emit_print_call`, `_print_value`, `_print_words`,
      `lower_spread_print`, and `is_spread_print`.
- [x] Run `just jasmin-snapshot` before any compiler edit.
- [x] Add `tests/idioms/print_eval_order.py` covering:
      - `print(1, f(2))` and `print(f(1), f(2), f(3))`
      - `sep=` evaluated once on 0, 1, and 3 args (`print(sep=s())`,
        `print(1, sep=s())`, `print(1, 2, 3, sep=s())`)
      - keyword source order (`sep=s(), end=e()` vs `end=e(), sep=s()`)
      - mutable aliasing and `__str__` timing: `print(xs, xs.pop())`,
        `print(b, b.bump())`, `print(b, *[b.bump()])`,
        `print(1, *items(), Bad())`, `print(x, (x := 2))`
      - starred args with side-effecting `sep`/`end`, and user `def print`
        shadowing with a star
      - exceptions before output (`try/except`): `print(1, boom())`,
        `print(1, sep=boom())`, `print(1, end=boom())`,
        `print(1, flush=boom())`
      - `sep=None`, `end=None` (literal and `str | None` variable),
        `flush=True`/`False`/`f()`, `file=None`
      - `print` inside a generator, lambda, loop, and `async def` with
        `await`, plus mixed types (`float`, `long`, `bool`, `None`, `bytes`).
- [x] Confirm the idiom matches CPython and fails on the current JVM with
      `just test tests/test_pythonic_types.py`.
- [x] Add Jasmin assertions in `tests/test_print_call_and_bytes_text.py`
      (temps stored before first `System.out`, no temps on constant/single-arg
      calls; update `test_print_rejects_unsupported_forms` so `flush=True`,
      `file=None`, `sep=None`, `end=None` become positive tests while
      unknown/duplicate keywords and non-string `sep` stay rejected).

## Phase 2 — Fix evaluation order and keywords

- [x] Update `_print_words` (`Py2APK/compiler_j/calls.py:923`) and
      `_emit_print_call` (`Py2APK/compiler_j/calls.py:963`) to:
      - accept `sep` (`str | None`), `end` (`str | None`), `flush` (`bool`),
        and `file=None`
      - evaluate positional args then keywords in exact `node.keywords`
        source order using `_hold_value` (`Py2APK/compiler_j/comprehensions.py:308`)
        when a later expression may have side effects or when `sep` is reused
      - evaluate `sep=` even on 0 or 1 positional args (remove early return
        before keyword evaluation)
      - emit output only after all evaluations succeed; substitute `" "` /
        `"\n"` for runtime `null` `sep`/`end`; call `PrintStream/flush()V`
        when `flush` is truthy (register in `Py2APK/stdlib_cache.py` if
        needed).
- [x] Update `is_spread_print` (`Py2APK/compiler_j/passes/statements.py:155`)
      to respect user-defined `print` shadowing, and update
      `lower_spread_print` (`Py2APK/compiler_j/passes/statements.py:168`) so
      plain items, starred items (including strings, dicts, tuples,
      generators, empty lists), and keywords evaluate in exact CPython source
      order holding raw values (no eager `str()` or early `sep.join`),
      converting and writing only during output. Add AST-pass idempotence
      tests in `tests/test_ast_passes.py`.

## Phase 3 — Verification and closure

- [x] Run `just jasmin-diff`, verify only expected `print` diffs appear, and
      delete `.py2apk/jasmin-baseline.json`.
- [x] Update `docs/covered.md`, `docs/not-covered.md`, and (if pass changed)
      `docs/ast-passes.md`; run `ripwire . --doc-drift --legend=dict` until
      `drift="0"`.
- [x] Run `just check`, `just lint`, `just test tests/test_pythonic_types.py tests/test_print_call_and_bytes_text.py tests/test_ast_passes.py tests/test_cli_compile_calls.py`,
      and `ripwire . --quality-delta --format=lines`. Do not run
      `just full-test`.
- [x] Run cleanup (`sila clean --repo --dry-run` clean, no leftover temp
      files).
- [x] Record a `sila lesson` or `case`, run `sila facts verify`, write
      `goals/print-eval-order/evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`) and standalone `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `fix:` with
      `(goals/print-eval-order/goal.md)`, certify via `sila goals certify`,
      reconcile `sila goals`, and verify `sila goals --json` reports
      `implemented`, `verified`, and `unverified_count: 0`.
