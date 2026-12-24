# AGENTS.md

Rules for agents that work in this repo. 
For *why* the system is designed this way — see [README.md](README.md).

For *what comes next* — see [ROADMAP.md](ROADMAP.md).

The key words MUST, MUST NOT, SHOULD, SHOULD NOT, and MAY are used as in
RFC 2119 and RFC 8174. When you depart from a SHOULD, say so and why in the PR.

## Agent Language

Agent must write in ASD-STE100 Simplified Technical English. Use short sentences.
Agent must write for readers who use English as a second language.
Agent must write clearly, as one human talking to another human.

## Commands

The `justfile` is the one workflow for people, agents, and CI. You MUST run
housekeeping through `just`. If no recipe covers a task, add one first.

```bash
just check
just lint
just test
just full-test
just publish
```

For the full list, run `just` without arguments.


## Required reading

- Before you edit any `.py` file, you MUST read
  [docs/agents/python.md](docs/agents/python.md). After you edit, you MUST
  run `just lint`.
- Sila searches shared memory: lessons, fixes, and decisions from past
  sessions in this project and in other projects. When you are stuck on an
  error, or before you design a fix, you MUST search Sila first. Another Python
  project may have met the same problem.
  - `sila recall "<error text>"`: find how this error was fixed before.
  - `sila search "<q>" --omni`: search past sessions and docs.
  - `sila lesson "<symptom>" --cause=... --fix=...`: record a new fix.
  - `sila prime`: start a session, list the goals.
- Before you create or work on a goal under `goals/`, or write to project
  memory, you MUST read [docs/agents/sila.md](docs/agents/sila.md).
- Ripwire answers "where is it in this repo?". Sila answers "did we solve
  this before, in any project?". Use both before you search by hand.

## Code Graph Tooling (ripwire)

- You MUST NOT run `rg`, `grep`, `find`, `git grep`, or `ls -R`, and you
  MUST NOT search the code or the docs in any other way, until you have
  run `ripwire` for the same question. You MUST NOT fall back to another
  search tool unless `ripwire` failed to answer that question, and if
  you do, you MUST say so in your report. Ripwire searches the code and
  the docs of this repo. For more, read
  [docs/agents/ripwire.md](docs/agents/ripwire.md). You MUST NOT read a
  whole source file before `ripwire` gives you its `file:line`; read
  only the returned range with `sed -n 'A,Bp;Bq' FILE`.
- Prefer the `ripwire` MCP verbs (`explore`, `batch`, `impact`,
  `edit_check`, `quality_delta`, `doc_drift`) when the MCP server is
  active — MCP sends legend definitions and bodies once per session and
  `batch` runs up to 16 reads in one round-trip. Over CLI, combine
  related discovery queries into one shell call (or `--batch=-`) instead
  of multiple explore round-trips.
- Keep CLI output compact:
  - Pass `--format=lines` (no XML legend, ~0.5× bytes; cannot combine
    with `--legend=`) on the row verbs: `--for`, `--callers`,
    `--callees`, `--defs`, `--impact`, `--uses`, `--grep`, `--regex`,
    `--exemplar`, `--quality-delta`, `--test-gate`, `--expand`.
  - Pass `--legend=dict` on XML-only verbs: `--clones`, `--lint`,
    `--metrics`, `--graph-query`, `--doc-drift`, `--hotspots`,
    `--pr-context`, `--safe-delete`.
  - Never pass `--legend=` to non-XML verbs (`--recall`, `--situ`,
    `--report`) — ripwire exits 1.
- Replace manual guesswork with deterministic ripwire calls:
  - **Docs & specs**: `ripwire . --recall="<topic>"` (no `--legend=`).
    Pass long issue/spec files via `--for=@issue.txt --format=lines`.
  - **Find code & reuse first**: `ripwire . --for="<task>" --format=lines`
    (add `--signatures-only` or `--token-budget=2000`; once one site is
    confirmed, rerun with `--given=FILE:SYM` to rank co-edit/sibling
    sites). Before writing a new helper, check `--exemplar="<task>" --format=lines`
    to match the house pattern.
  - **Stack traces & errors**: `ripwire . --from-trace=FILE` (or paste
    into MCP `from_trace`) to map frames straight to the innermost body.
  - **Exact literals & regexes**: `--grep=STR --format=lines` for
    literals (`--grep-in=any` for string literals and test fixtures);
    `--regex='PAT' --format=lines` for regex patterns.
  - **Call graph & closed claims**: `--callers=SYM --format=lines`,
    `--callees=SYM --format=lines`, and `--verify='calls(A,B)'` /
    `--verify='unused(X)'` to prove a claim instead of guessing.
  - **Graph queries (`ccx` & `doc`)**:
    `ripwire . --graph-query='ccx(kind(all,fn),15)' --legend=dict` for
    cognitive complexity ≥ 15;
    `ripwire <repo-or-lib> --graph-query='doc(kind(all,cls),"RE")' --legend=dict`
    to find components by their doc comments or docstrings (Rust
    structs use `cls`, not `struct`).
  - **Cross-root duplicates**: `ripwire . <framework-dir> --clones --ignore-tests --legend=dict`
    to catch code duplicating a framework or library helper.
- Mandatory edit & finish checks:
  - **Before editing a symbol**: run
    `ripwire . --impact=SYM --format=lines --limit=20` (or MCP `impact` /
    `batch`). **Before deleting a symbol**: run
    `ripwire . --safe-delete=SYM --legend=dict`.
  - **After editing a signature or contract**: run
    `ripwire . --edit-check=SYM --format=lines` (flags incompatible
    1-hop callers) and `ripwire . --test-gate --format=lines` (lists
    exact tests to run and exits 4 if untested symbols sit in the blast
    radius; use `--situ` for forgotten co-change partners).
  - **Before finishing**: run `ripwire . --quality-delta --format=lines`
    — or `ripwire . --quality-delta=BASE.. --format=lines` on a
    multi-commit branch to compare `BASE` against the live working tree
    (never bare `--quality-delta=BASE`, which checks `BASE` against
    `BASE~1`) — and `ripwire . --doc-drift --legend=dict` when you edit
    docs.
- Guardrails on known false positives: NEVER delete a `.pyi` stub to
  clear a `dead-code` gate; verify Python mixin `self.` overrides before
  removing code; never revert a reviewer-requested fix to clear
  `short-horizon-churn` (ask a human for a narrow ack); do not reshape
  unrelated test assertions just to silence shape-only test clones.

  
## Agent Tooling (aaah)

Setup: `pip3 install aaah`.

`aaah` reads bare Ansible tasks as JSONL from stdin. One batch is one planned,
idempotent task list: validated before each write, checked by a second run,
and undone with `aaah undo`. `sed` and scripts do none of this.

**Workflow**

- MUST create, edit, move, and delete files with `aaah <<'JSONL'`. MUST NOT use
  built-in edit tools, inline scripts, `sed -i`, or `>` for this.
- MUST put all of this agent's file changes in one batch (this does not block
  parallel subagents for disjoint scopes). MUST NOT send another batch unless a
  task failed or a result gave new facts.
- MUST read related files with one shell command. MUST NOT send one read call
  per file.
- MUST NOT write text before the first tool call or between tool calls. MUST
  send one summary at the end.
- MUST NOT run `aaah --help`, `--roles`, `--version`, or `--check`. For actions
  that are not here, MUST read `docs/agents/ansible.md`.
- If you break a rule here, MUST tell the user in the summary or append it to
  `docs/agents/failure-acks.md`.

**Which action**

- If an `op` below does the change to existing code (rename, move, …): MUST use
  `ast_refactor`. AST tasks are deterministic: the same input gives the same
  result, and all references change. Text that you type is not.
  - Python AST: `ast_refactor` (`op`:
    `rename`|`move`|`move_file`|`signature`|`extract`|`inline`|`imports`;
    `path`, `symbol`?, `to`?, `lines`?, `params`?). Same code pattern in many
    places: MUST use `ast_restructure` (`pattern`, `goal`, `paths`?).
  - If an AST task still fails after the step in its message, or its result is
    wrong, MUST use `aider_edit`. MUST NOT use `sed` or your own script.
- Other edits: `aider_edit` (`@blocks`, `autofix`?).
- One short string: `text_replace`
  (`edits: [{path, old_text, new_text, replace_all?}]`, `autofix`?).
- New file: `copy`. Delete: `file` with `"state": "absent"`.
- `autofix: true` fixes the imports (Python, Go) or formats the file (JS/TS).

**`aider_edit`** (compact replacement for unified diff, disjoint chunks, optional skip or skip-and-capture)

- Header: `path` above each chunk (`path:START-END` when ambiguous).
- Lines: SEARCH lines MUST be whole (or one unique `prefix...`).
- Skip/capture (SHOULD NOT retype >5 existing lines):
  - `...name` in SEARCH -> capture; MUST paste `...name` in REPLACE (chunk-local,
    or cross-chunk move).
  - `...` or `...deleted` in SEARCH -> delete skipped lines (omit in REPLACE).

**JSONL**

- One JSON task per line. Long text: `<<< @name` … `>>> @name`, bound with
  `"@key": "name"`. Use another heredoc delimiter (e.g. `<<'AAAH_EOF'`) if the
  text contains a `JSONL` line.
- Ansible task keywords go beside the action: `register`, `when`,
  `changed_when`, `loop`, `vars`.
- `{{ name }}` is filled in if `name` comes from `loop`, `vars`, `register`,
  `set_fact`, or `-e`. Other `{{ }}` and raw blocks stay literal.

**After an error**

- MUST do the step that the message gives. MUST NOT send tasks again that show
  `changed`.
- `aaah undo` restores the last batch, but not `file`, `command`, or `shell`.

One-batch example:

```bash
aaah <<'JSONL'
<<< @b
pkg/cli.py
<<<<<<< SEARCH
def run_build(args):
...body
    return err
=======
def run_build(args):
...body
    return f"build: {err}"
>>>>>>> REPLACE

pkg/util.py:80-110
<<<<<<< SEARCH
    return None
=======
    return err
>>>>>>> REPLACE
>>> @b
<<< @content
# Note
>>> @content
{"copy": {"dest": "docs/note.md", "@content": "content"}}
{"file": {"path": "old.txt", "state": "absent"}}
{"aider_edit": {"@blocks": "b", "autofix": true}, "register": "ed"}
{"shell": "just lint && just test", "when": "ed.changed", "changed_when": false}
{"text_replace": {"edits": [{"path": "README.md", "old_text": "v1", "new_text": "v2"}]}}
{"ast_refactor": {"op": "rename", "path": "pkg/cli.py", "symbol": "run_build:out", "to": "out_path", "docs": true}}
{"ast_refactor": {"op": "signature", "path": "pkg/cli.py", "symbol": "run_build", "params": {"add": [{"name": "dry_run", "default": "False"}]}}}
{"ast_restructure": {"pattern": "old_call(${a}, ${b})", "goal": "new_call(${b}, ${a})", "paths": ["pkg/"]}}
JSONL
```
<!-- /aaah -->


## Repository layout

- `Py2APK/` — Python package. `cli.py` routes the command-line interface and is
  exposed as the `py2apk` console script. Command implementations use
  `cli_<COMMAND>.py`; compiler backends use `compiler_<target>.py`.
  `Py2APK/stdlib/` holds the packaged fallback for `import` and the
  helpers the Jasmin compiler calls (`py2apk.slice_start`, `slice_stop`,
  `chr`, `range`). A fallback that uses a Python name keeps that
  Python signature. Do not invent a function Python does not have.
  A helper only the compiler calls lives in `Py2APK/stdlib/py2apk.py`.
  A fallback that mirrors a Python module lives at that module's path.
  After editing anything under that directory, touch it
  (`touch Py2APK/stdlib`). Linux updates a directory mtime when a name
  is added or removed, not when a file's bytes change. Setup and
  compile rebuild `~/.cache/py2apk/stdlib_j/` from that mtime, or from
  a newer `.py`, then touch the cache directory. A changed compiler, or a
  build that failed, also rebuilds the cache: `.compiler_stamp` there and
  in `.py2apk/j/` holds a hash of the compiler. The next compile of a
  project then compiles all its sources again.
- `templates/` — non-code project assets installed under
  `share/py2apk/templates`; `setup.py` builds the recursive data-file mapping.
- `docs/` — internal implementation notes.
- `tests/idioms/` — small programs. Each must print the same text on the
  JVM and on CPython. Add one for each new form of Python.
- `README.md` — user-facing purpose, commands, and high-level design.
- `ROADMAP.md` — planned compilation targets and build stages.
- `pyproject.toml` — package metadata and authoritative runtime dependency list.
- `requirements.txt` — convenience mirror of runtime dependencies for local setup.

## Tools and setup

This repository uses pure Python. The APK build pipeline also requires Java and
three build JARs: apktool, Jasmin, and R8 (whose CLI supplies D8). The setup
command additionally retrieves uber-apk-signer for development signing.

Use Python 3.10 or newer with the system interpreter and `pip`. Do not use a
virtual environment or `uv` in this repository. A typical local setup is:

```sh
python3 -m pip install -r requirements.txt
python3 -m pip install -e .
```

The approved runtime dependencies are:

- `tqdm` for progress reporting.
- `PyYAML` (imported as `yaml`) for YAML parsing.

## Current state

`Py2APK/__init__.py` is currently empty scaffolding. `Py2APK/cli.py` implements
`setup`, `init`, `compile`, and `build` argument parsing. `setup` uses `cli_setup.py` to cache the toolchain under `~/.cache/py2apk`
and symlink it into the `jars/` sibling of a writable packaged `templates/`
directory, or into an explicit `--dst`. Jasmin and R8 come from Maven. Apktool
and uber-apk-signer come from GitHub releases because those versions are not
on Maven Central. Setup also creates `~/.local/share/py2apk/default.keystore`.
`init` uses `cli_init.py` to create a new directory from packaged template
assets. `compile` uses `cli_compile.py` for incremental discovery and
`Py2APK/compiler_j` to compile the currently supported typed Python-like subset to
Jasmin, including f-strings and a small set of `java.lang` aliases. API
signatures come from the project's `jars.db`, written by
`fetch_jars` and `fetch_platform` (`cli_fetch_jars.py`, `cli_fetch_platform.py`).
`build` uses `cli_build.py` to run compile, Jasmin, R8, apktool, and
uber-apk-signer. The unsigned APK keeps the name in `apktool.yml`'s
`apkFileName`. The signed APK is that name with `.signed` before `.apk`.
Build output discovery must not glob `dist/`, because both files remain
there. Apktool builds the project directory. Intermediates live in
`.py2apk/`. `classes.dex` is written at the project root.

Naming conventions:

- `cli_<COMMAND>.py` owns the implementation of a non-trivial CLI subcommand;
  keep `cli.py` focused on argument parsing and dispatch.
- `compiler_<target>.py` owns source emission for one compiler target.
  The Jasmin backend is the package `Py2APK/compiler_j`; a future direct
  Smali backend would be `compiler_smali.py`.

The intended build flow is:

```text
Python AST -> Jasmin (.j) -> jasmin.jar -> .class -> r8.jar -> .dex -> apktool -> .apk
```

## Validation

After each build, run both of these from the repository root and leave
them green:

```sh
just check
just lint
```

`just check` typechecks `Py2APK` with ty. `just lint` runs Ruff on the
repository, including `Py2APK/stdlib` and `templates`.

You MUST ONLY selectively run tests related to the changes you made.
You MUST NOT run a full sweep of unit tests (not `just full-test`, not
unittest discovery across the whole suite, and not unrelated test files).

Use `just test` (the default incremental selector) or pass specific test
files to `just test`:

```sh
just test
just test tests/test_gzip_decompress.py
```

It runs four files at a time. When it finds no test for a changed `.py`
file, it fails. Then name a test file.

`just full-test` is reserved for major releases only. For `sila gate`, use
`sila gate --pre-commit` (or `sila gate`, which uses `just test`).

For packaging changes, also validate with:

```sh
python3 -m pip install --no-deps --no-build-isolation .
python3 -c "import Py2APK"
py2apk --help
```

## Artifact policy

Do not commit generated build output, downloaded JAR files, virtual
environments, Python caches, compiled classes, DEX files, or APK files. Add
appropriate ignore rules before tools begin producing these artifacts.

Run `./clean.sh` to remove the setuptools-generated `build/` and
`py2apk.egg-info/` directories and all `__pycache__/` directories.

## UI thread and thread pool

Android shows "App Not Responding" (ANR) when the UI thread is blocked.

- You SHOULD NOT implement a feature or a template that can lead to an ANR.
- Work that takes time SHOULD go to a pre-allocated thread pool with ready
  threads. The pool SHOULD NOT start with zero threads.
- The pool MAY grow, but it MUST NOT grow without limit. It SHOULD have a
  ceiling, and more work waits in a queue.
- The ceiling MUST NOT lead to a deadlock.

## Do

- After each build, run `just check` and `just lint` and leave both green.
- Keep `pyproject.toml` and `requirements.txt` synchronized for runtime
  dependencies.
- Use the standard library where practical and keep the build pipeline usable
  without Android Studio.
- Update `README.md`, `ROADMAP.md`, and internal documentation when behavior or
  architecture changes. Before trusting or editing those files, follow
  ripwire-fresh-eyes and run `ripwire . --doc-drift --legend=compact`.
  Correct each flagged anchor until the report shows `drift="0"`.
  That pass checks file:line refs, backticked symbols, and numeric
  anchors. Check prose claims about what compiles against `Py2APK/compiler_j`.
- A new form of Python that can be written as a form that compiles SHOULD be
  a processor in `Py2APK/compiler_j/passes`, not new code in the Jasmin
  writer. See [docs/ast-passes.md](docs/ast-passes.md).
- Preserve the staged pipeline so intermediate output can be inspected and
  failures can be diagnosed.
- Keep the success path flat. A failing check returns early (never-nester).

## Don't

- Do not use or create virtual environments (`venv`, `.venv`, and similar).
- Do not use `uv`; use `python3 -m pip` for package operations.
- Do not add new dependencies without explicit confirmation.
- Do not claim planned CLI commands or build stages work before they are
  implemented and validated.
- Do not commit generated or downloaded build artifacts.
- Do not nest the success path under a passing `if`. Return from the
  failing guard instead.

<!-- sila:begin (managed by sila; content inside is regenerated by `sila install` / `sila agents sync`) -->
<!-- sila:meta rev=1 scope=core hash=59cb217132170414 -->
## 0. Safety Rails (NEVER Do This)
- No unprompted remote push: Local commits are autonomous; remote push requires user consent.
- No unauthorized repo creation or re-homing: NEVER run 'gh repo create' or push external specs to personal namespaces; fail closed on auth hurdles.

## 1. Working Relationship & Discipline
- Concise and direct.
- Terminal Markdown: Keep visible line and table width under 80 chars; no hard breaks inside bullets or links.
- Decision Brief & `/adoo` Receipts: Lead with 1-line verdict ("X happens because Y, confirmed by Z"), compact receipt/risk table, file links, and a 1-line next action at the end (never bury actions or questions in prose). No 1-5 scores.
- Verified Repo Runbook Primacy: Never guess commands; verify exit code 0 locally.
- Closed-Loop Goal Attribution (6 Steps) for `goals/<slug>/`:
  1. Check every completed task `- [x]` in `goals/<slug>/plan.md`.
  2. Write markdown evidence with a standalone `Verdict: PASS` line.
  3. Commit with `(goals/<slug>/goal.md)` or `[goal: <slug>]` under `feat:`, `fix:`, `refactor:`, `perf:`, or `chore:` (`docs:`/`test:` ignored).
  4. Certify via `sila goals certify <slug> --evidence=goals/<slug>/evidence.md` or `sila goals audit <slug>`.
  5. Run `sila goals` to reconcile `goals/README.md` and commit receipts.
  6. Verify `sila goals --json` reports `status: "implemented"`, `verification_status: "verified"`, `unverified_count: 0`, and clean `git status`.

## Sila Trigger Contract

Memory writes are required by the goal contract and enforced by `sila gate`.
- `sila prime` (start) → briefing + goals.
- `sila recall "<symptom>"` (stuck) → prior resolutions.
- `sila memo "<directive>" --files=...` (decision) → grounded directive.
- `sila lesson "<symptom>" --cause=... --fix=...` (solved) → grounded lesson.
- `sila case "<intent>" --approach=... --invariant=...` (pattern) → case record.
- `sila facts verify` (grounding) → file/ledger evidence.
- `sila gate` (before commit) → deterministic quality receipt.
- `sila handoff "<summary>" --open=...` (end) → handoff record.
- `sila sync` (after changes) → cross-harness continuity.
- `sila salam`, `sila guide`, `docs/reference.md` → detail.
- Prior research/specs (BEFORE grep/find): `sila search "<q>" --omni` (`omni_search`), `sila search expand <id>` (`get_message_context`), `sila doc search "<q>"` (`search_docs`).
- Activity/domains/review/skills: `sila standup last 24h`, `sila digest --since=24h`, `sila recap`; `sila guide` (`get_operational_guidebook`), `sila learn`, `sila persona`, `sila hire --for-goal=<slug>`, `sila audit` (`audit_goal`), `sila skill` (`skill_search`, `skill_load`).
- Symbols/decisions: `sila edit-check --symbol=<sym>`, `sila safe-delete --symbol=<sym>`, `sila note --symbol=<sym>`, `sila decision` (`create_decision`), `sila vision triage`.

---

## Stack-Specific Standards (Python)

- Type Hinting & Mypy: Full PEP 484 type annotations on all function signatures; enforce strict typing.
- Pure Functions: Prefer dataclasses, pydantic frozen models, and pure transformations over deep mutable class hierarchies.
- Resource Management: Always use context managers ('with' statements) for file and network handles.

---
<!-- sila:end -->
