# Ripwire: find docs and navigate code

Read this file before you search the code or the docs. The key words MUST,
MUST NOT, SHOULD, SHOULD NOT, and MAY are used as in RFC 2119 and RFC 8174.

Ripwire is required (`v0.7.3+` recommended). `just lint` fails when it is not
on `PATH`. Get it from https://github.com/redhat-et/ripwire/releases.

Ripwire indexes the source code and the Markdown docs in this repo. It answers
with the symbol, the file, and the line. You SHOULD use it before you `Read`
a whole file, `rg`, `grep`, or `find`. Run each command from the repo root.

## Compact output and batching

Prefer the `ripwire` MCP server when active: it sends each legend definition
and full symbol body once per session, and MCP `batch` runs up to 16 read
queries in one round-trip.

When using the CLI, keep output compact:

| Verb group | Flag | Notes |
|---|---|---|
| Row verbs (`--for`, `--callers`, `--callees`, `--defs`, `--impact`, `--uses`, `--grep`, `--regex`, `--exemplar`, `--quality-delta`, `--test-gate`, `--expand`) | `--format=lines` | One line per row, zero XML legend (~0.5× bytes). Cannot combine with `--legend=`. |
| XML-only verbs (`--clones`, `--lint`, `--metrics`, `--graph-query`, `--doc-drift`, `--hotspots`, `--pr-context`, `--seams`, `--deps`, `--dead-code`, `--quality-panel`, `--lego`) | `--legend=dict` | Replaces the 1.5–4 KB XML legend with a 1-line `dict=` pointer (-9% to -58% bytes). |
| Large flat lists (`--callers`, `--callees`, `--uses`, `--impact`) | `--format=columnar` | Parallel arrays; ~15–60% smaller than XML on multi-row results. |
| Non-XML verbs (`--recall`, `--situ`, `--report`, `--quality-ack`, `--quality-baseline`) | *(no `--legend=`)* | Passing `--legend=compact` or `--legend=dict` exits 1. |
| Long CLI sessions (10+ calls to XML verbs) | `--legend-have=<hash>` | Read `ripwire --legend-dict=core` once (1.5 KB) and pass its `have=` hash on later calls. |
| Multiple symbol lookups at once | MCP `batch` or `--batch=-` | Avoid shell loops; combine related CLI discovery queries in one shell call instead of multiple explore round-trips. |

`--legend=compact` is already the CLI default on XML verbs; only pass
`--legend=full` when you need prose definitions explained.

## Not sure which command fits

```bash
ripwire . --help-task="who calls physicalAbs"
```

It recommends one command and shows why. It does not run the command.
Backtick a symbol name (`` `physicalAbs` ``) so it routes by name.

## Find documentation

| Question | Command |
|---|---|
| Which doc talks about a topic? | `ripwire . --recall="resolve limits"` |
| Which docs name a symbol? | `ripwire . --mentions=SYM --legend=dict` |
| Are doc anchors still valid? | `ripwire . --doc-drift --legend=dict` |
| Where is an exact error text or key? | `ripwire . --grep='rerun with' --format=lines` |
| Where is a regex pattern? | `ripwire . --regex='err[A-Z]\w+' --format=lines` |

`--recall` serves the best sections of `SPEC.md`, `ROADMAP.md`, `docs/`,
and `goals/`. It is faster than reading those files in full. Do not pass
`--legend=` to `--recall`.

For `--grep` and `--regex`:
- `--grep` is **literal**; use `--regex` for regex patterns.
- `--grep` suppresses string-literal hits in test files by default; add
  `--grep-in=any` when searching string literals or test fixtures.

## Navigate code

| Question | Command |
|---|---|
| Where is a symbol defined? | `ripwire . --defs=NAME --format=lines` |
| What code does a task touch? | `ripwire . --for="token file reading" --format=lines` |
| Pass a long issue/spec to `--for` | `ripwire . --for=@issue.txt --format=lines` |
| Confirmed one edit site; where else? | `ripwire . --for="<task>" --given=FILE:SYM --format=lines` |
| Match the repo's house pattern before writing | `ripwire . --exemplar="<task>" --format=lines` |
| Map a stack trace or compiler error to code | `ripwire . --from-trace=trace.txt` (or MCP `from_trace`) |
| Show one function and its callees | `ripwire . --expand=SYM --format=lines` |
| Who calls it (one hop)? | `ripwire . --callers=SYM --format=lines` |
| What does it call? | `ripwire . --callees=SYM --format=lines` |
| Every read, write, and call site | `ripwire . --uses=SYM --format=lines` |
| Prove a closed claim (`calls` / `unused`) | `ripwire . --verify='calls(A,B)'` · `--verify='unused(X)'` |
| How does A reach B? | `ripwire . --path=A,B --legend=dict` |
| How do A, B, and C connect? | `ripwire . --connect=A,B,C --legend=dict` |

When a name has more than one definition, use the `sel=` value that
`--defs` prints (e.g., `cmd/fs-relay/installdir.go:physicalAbs`) or a
line seed `@FILE:LINE`.

To keep an answer short:

- `--for`: add `--signatures-only` or `--token-budget=4000`. `--for`
  ignores `--max-tokens`.
- `--recall`, `--connect`, and the default map: add `--max-tokens=4000`.
- `--impact`: add `--limit=20` (and `--format=lines`).

## Graph queries (`ccx` and `doc`)

Use `--graph-query='EXPR' --legend=dict` when you need to combine
conditions that a single fixed verb cannot express. Single-quote `EXPR`.

| Question | Command |
|---|---|
| Functions over cognitive complexity bar (15) | `ripwire . --graph-query='ccx(kind(all,fn),15)' --legend=dict` |
| Complex functions inside one package | `ripwire . --graph-query='and(ccx(all,15),file(all,"^internal/wire/"))' --legend=dict` |
| Find a component by its doc comment / docstring | `ripwire <repo-or-lib> --graph-query='doc(kind(all,cls),"title bar\|navigation")' --legend=dict` |
| High-fan-in API surface (10+ callers) | `ripwire . --graph-query='fanin(all,10)' --legend=dict` |
| Blast radius (≤3 hops) of a complex cluster | `ripwire . --graph-query='callers(and(ccx(all,15),file(all,"src/")),3)' --legend=dict` |

- `ccx(SET, N)` filters by SonarSource cognitive complexity (matching
  `ccx=` on `--metrics` and `--quality-delta`), while `cx(SET, N)` stays
  cyclomatic. Rows carry the tested metric (`ccx=`, `cx=`, `in=`).
- `doc(SET, "RE")` matches the full doc comment (reading past Rust
  `#[derive(...)]` and TS/JS/Dart `@Decorator` lines) or Python docstring,
  ASCII case-insensitive. In Rust, `struct` items are indexed as
  `kind(all,cls)`, not `kind(all,struct)`.

## Cross-root duplicates and framework reuse

Ripwire merges 2–16 roots into one labeled graph with a shared warm
snapshot. Pass both your repo and a framework or library checkout (or a
`<git-url>`) to avoid reinventing helpers that already exist:

| Question | Command |
|---|---|
| Does my repo duplicate framework/library helpers? | `ripwire . <framework-dir> --clones --ignore-tests --legend=dict` |
| Does a framework already have a component for this? | `ripwire <framework-dir> --graph-query='doc(kind(all,cls),"RE")' --legend=dict` |
| Search across repo and framework together | `ripwire . <framework-dir> --for="<task>" --format=lines` |

`--clones` uses the same 18-token exact floor as `--quality-delta`
(and 40 tokens for Type-3 near-misses) and reports root-prefixed paths
plus `cochange="C/T"`. When a large library has many internal clones,
pass `--page-bytes=0` and filter to `<group>` elements whose `<f p="..."/>`
roots span more than one root.

## Before you change a symbol

You MUST check the blast radius before you change or delete a symbol that
has callers. `--callers` is one hop only. It is not enough.

| Question | Command |
|---|---|
| What breaks, through all hops? | `ripwire . --impact=SYM --format=lines --limit=20` |
| Check impact of several symbols at once | MCP `batch` (or `ripwire . --batch=-`) |
| Can I safely delete a symbol? | `ripwire . --safe-delete=SYM --legend=dict` |
| Which tests must I run (and is anything untested)? | `ripwire . --test-gate --format=lines` (exits 4 if untested symbols sit in the radius) |
| Which tests reach a file? | `ripwire . --affected=FILE1,FILE2 --legend=dict` |
| Mid-task summary (blast radius + tests + co-change) | `ripwire . --situ` (add `--task="<goal>"` for co-edit hints) |

## Before you say "done"

| Question | Command |
|---|---|
| Did my edit change a contract? | `ripwire . --edit-check=SYM --format=lines` |
| What did my uncommitted change make worse? | `ripwire . --quality-delta --format=lines` (or `just lint`) |
| What did my whole multi-commit branch make worse (including uncommitted edits)? | `ripwire . --quality-delta=BASE.. --format=lines` |
| What did a committed range make worse? | `ripwire . --quality-delta=BASE..HEAD --format=lines` |
| Are doc anchors intact? | `ripwire . --doc-drift --legend=dict` |

> **Pitfall:** NEVER run bare `ripwire . --quality-delta=origin/main` to
> check a feature branch. A single revision `=REV` compares `REV` against
> `REV~1` (the last commit on `main`) and reports a false `gating="0"`.
> Always use `BASE..` (to include uncommitted edits) or `BASE..HEAD`
> (committed range).

`--quality-delta` checks 16 kinds (`complexity`, `verbosity`, `nesting`,
`params`, `duplication`, `dead-code`, `api-surface`, `error-masking`,
`short-horizon-churn`, `new-clone-of-reused-helper`, `placeholder`,
`defect-shape`, `tangle`, `coupling`, `super-linear`, `perf-shape`).
It exits 2 when `gating="N"` > 0:

- existing code gets worse on a major kind, or
- a new function hits a defect-shape gate (`format-arity`, `npos-wrap`,
  `unsigned-wrap`), the ceiling (`ccx >= 60` or `>= 240` lines), or
  `tangle >= 6` (in supported languages).

Exit 0 means nothing gated, not "clean": inspect `origin="new-symbol"`
rows too. Fix real regressions; accept a row only when the fix is wrong,
not when it is work. "Later" is not a reason.

### Known false-positive guardrails

- **`.pyi` type stubs (`dead-code` & `--doc-drift`):** NEVER delete a
  `.pyi` stub to clear a `dead-code` gate. Stubs mirror external APIs;
  "no caller in this repo" does not mean dead. In `--doc-drift`, treat
  unstubbed foreign symbols under a `.pyi` stub package as partial-stub
  unchecked rather than broken docs.
- **Python mixin overrides (`dead-code`):** Calls through `self._method()`
  to a base `NotImplementedError` stub may not bind sibling mixin
  overrides; verify the MRO before treating a mixin method as dead.
- **`short-horizon-churn` on review fixes:** Do NOT revert a
  reviewer-requested fix to clear a churn gate; report it to a human for
  a narrow ack.
- **Shape-only test clones:** Consolidate real duplicated test helpers,
  but do not reshape unrelated test assertions into artificial loops just
  to clear a shape-only test clone row.

## Accepted findings

`.ripwire_quality_acks` lists the findings that the project accepted. An
accepted row stops failing `just lint` until it gets worse than when it was
accepted. Then it fails again.

`just lint` compares the working tree with `HEAD`. After a commit, an
accepted finding is part of `HEAD`, so ripwire no longer reports it. A row
is needed only for the change that adds the finding. Remove rows from older
changes: git history keeps the record.

- Only a human accepts a finding. An agent MUST NOT run `just ack` or
  `ripwire --quality-ack`, and MUST NOT edit `.ripwire_quality_acks`.
- When a row fails and the fix is wrong, the agent stops. It tells the
  human why, and suggests the exact `just ack` command with a reason. The
  human decides and runs it.
- Accept only a row that fails `just lint`. Other rows do not block, so
  they need no entry.
- Use `just ack KIND PATH "REASON"`. It accepts the rows of one kind in one
  file, shows them, and asks for confirmation. It refuses to run without a
  terminal. `ripwire --quality-ack` accepts every open row at once, with
  one reason, so do not use it (when running ripwire directly, prefer
  `--ack-only=gating` or the narrow ack command ripwire prints).
- The reason MUST be at least 30 characters and MUST name where the
  decision is recorded: a limit (`L5`), an issue (`#12` or a URL), or a file
  (`docs/`, `goals/`, `SPEC.md`, `ROADMAP.md`, `AGENTS.md`).
- `just lint` checks every row added since `main`, so a row added another
  way also fails.
- Copy each new row into the PR description. A human reviewer approves
  each one.
- `just lint` does not check generated code or the CI workflow YAML
  (`.github/workflows/`), so they need no rows.

## Generated code

`internal/wire/fsrelay_generated.go` comes from `just flatc`. Ripwire has no
setting to skip a committed file, so each command must skip it:

- `just lint` and `just complexity` skip it already.
- Navigation shows it. That is useful when you need a FlatBuffers accessor.
  To leave it out, add `--exclude=_generated.go`, for example
  `ripwire . --for="<task>" --format=lines --exclude=_generated.go`.
- You MUST NOT edit it. Change `internal/wire/fsrelay.fbs`, then run
  `just flatc`.

```bash
just ack short-horizon-churn internal/local/resolve.go \
  "L5: one public step rule replaces the distinct-prefix rule (docs/limits.md)"
```

## Code quality

| Question | Command |
|---|---|
| Where do bugs likely hide? | `ripwire . --hotspots --legend=dict` |
| Which functions are most complex? | `ripwire . --graph-query='ccx(kind(all,fn),15)' --legend=dict` (or `just complexity <package>`) |
| Which complex code has no test? | `ripwire . --metrics --legend=dict --top-k=2000` |
| A full quality report (no gate) | `ripwire . --quality-panel=default --legend=dict` |
| Delta Maintainability Model score for a diff | `ripwire . --dmm=BASE..HEAD --legend=dict` (or `--dmm=BASE..` / `--dmm`) |
| Struct/class field coupling (Divergent Change) | `ripwire . --field-affinity --legend=dict` |
| Stale or contradictory doc comments | `ripwire . --comment-coherence --legend=dict` |
| Corpus naming drift | `ripwire . --naming-consistency --legend=dict` |
| Module communities, ABI/layout, or dark flags | `--communities`, `--abi`, `--layout=STRUCT`, `--flags` (all with `--legend=dict`) |
| Check for oversized/skipped files or index health | `ripwire . --skipped --legend=dict` · `ripwire . --doctor --legend=dict` |
| Scan untrusted `SKILL.md` or `.mcp.json` files | `ripwire . --scan-skills=<dir>` (`CRITICAL` is a hard block) |

`--hotspots` ranks files by churn × ccx (and shows churn-only and
size-only sibling rankings). A row with a high `ccx=` and no `tested=` is
untested logic. Write a test before you change it. Complexity grows with
size: use it to choose where to look, not as a verdict.

## Limits

- Call edges are matched by name. A row with `amb=` is a guess. Read the
  source at that call before you rely on it.
- Each count is a floor, not a total.
- A call through a dispatch table is not a direct call edge (`--callers`
  shows the table entry as `value_refs`, and `--impact` now flags the cut
  rather than claiming full coverage). To find the tests reaching a
  table-dispatched handler, also run `--affected=FILE`.
- `--uses` on some Go receiver methods may still undercount compared to
  `--callers` (tracked in
  https://github.com/redhat-et/ripwire/issues/1027).
- `.pyi` stub `dead-code`, Python mixin `self.` overrides, and
  `short-horizon-churn` on review fixes are tracked upstream in
  https://github.com/redhat-et/ripwire/issues/1064.
- Ripwire shows structure. It does not replace `just check` or
  `just verify`.
