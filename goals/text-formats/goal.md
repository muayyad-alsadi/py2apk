# Goal: `str.format`, `format()`, `format_map`, and `%` forms as f-strings

## Goal Description

f-strings compile now, with the full format mini-language. These other
formatting forms do not. Processors of `ast-passes` lower each one to
f-strings (with shared node builders, left-to-right tuple pre-evaluation,
and percent-alignment helpers), while fixing an existing `!r` `None` bug
in `fmt_repr_str`.

| Form | What the processor writes |
|---|---|
| `"{0:04d} {1!r}".format(n, s)`, `"{0.x} {d[k]}".format(...)`, `"{0:{1}d}".format(n, w)` | `f"{n:04d} {s!r}"` etc., holding args left-to-right via tuple `(h1 := ..., ..., f"...")[-1]` when repeated, out of order, or unused |
| `"{name}!".format_map(m)` | `f"{m['name']}!"` (holding `m` once when not a `Name`) |
| `format(x)` and `format(x, ".2f")` | `f"{x}"` and `f"{x:.2f}"` (literal spec only; skipped if `format` is shadowed) |
| `"%(name)04d!" % m` and `"..." % {...}` | f-string (`f"{m['name']:04d}!"`, works on `dict[str, object]`, holding `m` once) |
| `"%*d" % (w, n)`, `"%*s"`, `"%-*s"`, `"%.*f"`, `"%*.*f"` | f-string (format then pad for non-`0` width so negative width aligns left; `max(p, 0)` for `%.*f`) |
| `"%s"` / `"%r"` on objects, lists, `T \| None`, and `%ld`/`%hd`/`%Lf` | f-string (`{x!s}`, `{x!r}`); ignore C length letters in `_parse_percent_spec` |

The template (and the `spec` in `format(x, spec)`) must be a string
literal. A variable template or dynamic spec keeps a clear error.

Each grammar (`str.format` and `%`) has its own small parser; they share
f-string node builders, tuple pre-evaluation, and percent alignment
helpers.

Prerequisite `ast-passes` is already implemented.

## Dependencies & Execution Order
- **Mode**: Dependent (requires prerequisite goals)
- **Depends On**: ast-passes
- **Sequence**: 29
- **Shape**: ship
- **Tier**: roadmap
- **Memory Protocol**: required

## Files to Touch
- Py2APK/compiler_j/passes/__init__.py
- Py2APK/compiler_j/passes/text_formats.py
- Py2APK/compiler_j/infer.py
- Py2APK/compiler_j/types.py
- Py2APK/stdlib/py2apk.py
- tests/test_ast_passes.py
- tests/test_cli_compile_fstring.py
- tests/idioms/text_formats.py
- docs/ast-passes.md
- docs/covered.md
- docs/not-covered.md
- README.md
- ROADMAP.md

## References
- **Shared Understanding & Fact Sheet**: [`goals/text-formats/facts.md`](facts.md)
- **Execution Plan**: [`goals/text-formats/plan.md`](plan.md)

## Memory Plan
- **Prime**: run `sila prime` (CLI) or `prime_context` (MCP) at task start and record the briefing timestamp.
- **Recall**: run `sila recall "<symptom or design question>"` before implementation; record each query and match count.
- **Writes**: record at least one `memo`, `lesson`, or `case` grounded to a file in this goal; use a `case` when the goal introduces a reusable mechanism.
- **Facts**: run `sila facts verify` before certification and record the exit code and violation delta.
- **Handoff**: run `sila handoff "<summary>" --open="..."` at session end and record the handoff ID.
- **Evidence**: embed a `sila/memory-writes/v1` block under `## Memory Writes`, per `memory-protocol-goal-contract`.

## Cleanup After Implementation
- **Workspace artifacts**: delete build and cache output created by this goal (`dist/`, `bin/`, `sila`, `.cache/`, coverage and profile dumps, `*.test`) before certification; these are gitignored and must not outlive the work.
- **Temp state**: remove goal-specific temp stores, fixtures, worktrees, and home/XDG sandboxes; no wildcard deletes, remove only what this goal created.
- **Verify**: `sila clean --repo --dry-run` reports nothing attributable to this goal, and `git status` stays clean.

## Done Condition
1. All tasks in `plan.md` are checked (`- [x]`); unchecked tasks block the `implemented` transition.
2. Implementation is committed with `(goals/text-formats/goal.md)` or `[goal: text-formats]` attribution under a `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` prefix.
3. Goal is certified (`goals/text-formats/certification.json` with `verified: true` or a signed `audit-receipt.json`) and any markdown evidence contains an explicit standalone `Verdict: PASS` declaration.
4. `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, and `unverified_count: 0` for delivered goals, with a clean `git status`.
