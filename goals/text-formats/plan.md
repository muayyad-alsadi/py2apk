# Plan: `str.format`, `format()`, `format_map`, and `%` forms as f-strings

Read [facts.md](facts.md) first. Prerequisite `ast-passes` is already
complete.

## Phase 1 — Baseline, `!r` bug fix, and tests

- [x] Run `sila prime` and record the time. Run `sila recall` for
      `format spec`, `percent formatting`, and `str.format`. Record each
      query and its match count. Run `ripwire . --impact=` for
      `_parse_percent_spec` and `fmt_repr_str`.
- [x] Run `just jasmin-snapshot` before any code edit so Phase 3 can
      verify zero unintended diffs on existing programs via
      `just jasmin-diff`.
- [x] Fix the existing `NullPointerException` in `fmt_repr_str`
      (`Py2APK/stdlib/py2apk.py`) when `x: str | None = None` is
      formatted with `f"{x!r}"`, run `touch Py2APK/stdlib`, and commit
      as a standalone `fix:` commit with `[goal: text-formats]`.
- [x] Add `tests/idioms/text_formats.py` covering:
      - `str.format`: positional, auto `{}`, named, `{{`/`}}`, `!s`/`!r`/
        `!a`, field paths (`{0.attr}`, `{d[key]}`, `{0[0]}`), nested
        specs (`{0:{1}d}`, `{x:{w}.{p}f}`), repeated args, out-of-order
        args with side-effect print log, unused args with side-effect
        log, and unannotated return functions.
      - `str.format_map(m)` and `"%(name)04d!" % m` (including mixed
        `dict[str, object]`, non-identifier keys `%(a-b)s`, `% {...}`
        dict literal, `%%` with mapping, and side-effecting `get_map()`
        called once).
      - `format(x)` (1 arg), `format(x, "")`, `format(x, ".2f")`, and
        shadowed local `format` function staying untouched.
      - `%*d`, `%*s`, `%-*s`, `%*i`, `%-*r`, `%.*f`, `%*.*f`, negative
        `*` width (`"%*d" % (-4, 7)`), negative `.*` precision
        (`"%.*f" % (-2, 3.5)`), `%*d % (w(), n())` evaluation order,
        `%s`/`%r` on objects/lists/`T | None`/`float`, and `%ld`/`%Lf`.
      - Tuple pre-evaluation hold idiom inside a lambda, a
        comprehension, a generator, and an `async def`.
- [x] Add negative/rejection tests in `tests/test_ast_passes.py` before
      Phase 2: non-literal template, non-literal `format(x, dyn_spec)`,
      `*args`/`**kwargs` in `.format()`, mixed `{}` and `{0}`, missing
      index/name, malformed `{`, mixed `%(k)s` + `%s`, `%(k)*d`,
      `%.*d`, and literal negative `%0*d` width.

## Phase 2 — Shared helpers and processors

All processors in `Py2APK/compiler_j/passes/text_formats.py`, registered
in `Py2APK/compiler_j/passes/__init__.py` **before** `closures_nested`
and `function_facts` (returning final-form ASTs per Rule 3).

- [x] Build shared helpers in `passes/text_formats.py`: `str.format`
      parser (`string.Formatter().parse`), field-path splitter
      (`_string.formatter_field_name_split` with unquoted string keys
      vs digit indices), `%` template parser, and left-to-right tuple
      pre-evaluation hold builder `((h1 := ...), ..., f"...")[-1]`.
- [x] Teach `_Reader` in `Py2APK/compiler_j/infer.py` that `.format()`
      and `format()` return `str`, and skip C length letters
      (`%ld`/`%hd`/`%Lf`) in `_parse_percent_spec`
      (`Py2APK/compiler_j/types.py`).
- [x] Implement `format(x)` / `format(x, literal_spec)` processor
      (unqualified, non-shadowed calls only; reject non-literal `spec`
      with `ctx.error`).
- [x] Implement `str.format` and `str.format_map` processors on literal
      templates (with conversions, field paths, nested specs, and
      left-to-right pre-evaluation including unused args).
- [x] Implement `%` mapping (`%(name)...` and `% {...}`), `%s`/`%r` on
      objects/lists/`None`/`float`, and `%*`/`%.*` processors (lowering
      to f-strings with format-then-pad for non-`0` width and
      `max(p, 0)` + `float()` for `%.*f`).
- [x] Add positive, negative, idempotence (`run_pass2` twice), and
      registration-order tests in `tests/test_ast_passes.py` and
      `tests/test_cli_compile_fstring.py`.

## Phase 3 — Verification

- [x] Run `just jasmin-diff` and confirm zero unintended diffs on
      existing programs.
- [x] Update `docs/ast-passes.md`, `docs/covered.md`,
      `docs/not-covered.md`, `README.md`, and `ROADMAP.md` (removing
      `str.format`, `format()`, `%(name)s`, `*` width/precision, and
      stale `!r` float/object claims). Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [x] Run `just check`, `just lint`, the full test suite one time, and
      `ripwire . --quality-delta --legend=compact`. Fix all failures.
- [x] Record a `sila case` for the template-to-f-string lowering and
      tuple pre-evaluation mechanism (plus a `lesson` for `fmt_repr_str`).
      Run `sila facts verify`, and write `goals/text-formats/evidence.md`
      with `Verdict: PASS` on its own line and a `sila/memory-writes/v1`
      block.
- [x] Remove `.py2apk/jasmin-baseline.json` and any temp files. Verify
      `sila clean --repo --dry-run` reports nothing from this goal. Run
      `sila handoff "<summary>" --open="..."` and record the ID.

## Phase 4 — Closure

- [x] Check all completed tasks in `goals/text-formats/plan.md`.
- [x] Run `sila gate` before the final commit.
- [x] Commit with `(goals/text-formats/goal.md)` under `feat:`.
- [x] Certify: `sila goals certify text-formats --evidence=goals/text-formats/evidence.md`,
      or `sila goals audit text-formats`.
- [x] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
