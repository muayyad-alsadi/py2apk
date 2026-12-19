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
just publish
```

For the full list, run `just` without arguments.


## Required reading

- Before you edit any `.py` file, you MUST read
  [docs/agents/python.md](docs/agents/python.md). After you edit, you MUST
  run `just lint`.
- You MUST NOT run `rg`, `grep`, `find`, `git grep`, or `ls -R`, and you
  MUST NOT search the code or the docs in any other way, until you have
  run `ripwire` for the same question. You MUST NOT fall back to another
  search tool unless `ripwire` failed to answer that question, and if
  you do, you MUST say so in your report. Ripwire searches the code and
  the docs of this repo. For more, read
  [docs/agents/ripwire.md](docs/agents/ripwire.md). You MUST NOT read a
  whole source file before `ripwire` gives you its `file:line`; read
  only the returned range with `sed -n 'A,Bp;Bq' FILE`.
- You SHOULD use graph verbs (`--for`, `--defs`, `--uses`, `--callers`,
  `--recall`) for symbols and concepts, reserve `ripwire . --grep` for
  non-symbol literals (error messages, flags, string constants), and
  add `--legend=compact` after your first `ripwire` call.
- Before you edit an existing function, method, or class, you MUST run
  `ripwire . --impact=SYM --legend=compact`. Before you finish, you
  MUST run `ripwire . --quality-delta --legend=compact` (and
  `--doc-drift` when you edit docs).
  - `ripwire . --recall="<topic>"`: find the doc sections on a topic.
  - `ripwire . --for="<task>"`: find the code a task touches. Add
    `--signatures-only` or `--token-budget=2000` to keep it short.
  - `ripwire . --callers=SYM` and `--callees=SYM`: one hop up or down.
  - `ripwire . --impact=SYM`: the blast radius, before you change SYM.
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

## Agent Tooling (aaah)

MUST, MUST NOT, SHOULD, SHOULD NOT: RFC 2119. Setup: `pip3 install aaah`.

`aaah` = Ansible as a harness. One batch is one planned, idempotent Ansible task
list: validated before each write, checked by a second run, and undone with
`aaah undo`. `sed` and scripts do none of this.

**Workflow**

- MUST create, edit, move, and delete files with `aaah <<'JSONL'`. MUST NOT use
  built-in edit tools, inline scripts, `sed -i`, or `>` for this.
- MUST put all file changes in one batch. MUST NOT send another batch unless a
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

**`aider_edit`**

- MUST write the file path above each chunk. If a chunk matches more than once,
  MUST add its exact first and last line: `path:START-END`.
- SHOULD NOT type more than 5 lines that exist already. `...name` in SEARCH
  and in REPLACE keeps them. `...` only in SEARCH deletes them.

**JSONL**

- One JSON task per line. Long text: `<<< @name` … `>>> @name`, bound with
  `"@key": "name"`.
- Ansible task keywords go beside the action: `register`, `when`,
  `changed_when`, `loop`, `vars`.
- `{{ name }}` is filled in if `name` comes from `loop`, `vars`, `register`,
  `set_fact`, or `-e`. Other `{{ }}` and raw blocks stay literal.

**After an error**

- MUST do the step that the message gives. MUST NOT send tasks again that show
  `changed`.
- `aaah undo` restores the last batch, but not `file` and `command`.

One-batch example:

```bash
aaah <<'JSONL'
<<< @b
pkg/cli.py:20-45
<<<<<<< SEARCH
def run_build(args):
...body
    return err
=======
def run_build(args):
...body
    return f"build: {err}"
>>>>>>> REPLACE
>>> @b
<<< @content
# Note
>>> @content
{"copy": {"dest": "docs/note.md", "@content": "content"}}
{"file": {"path": "old.txt", "state": "absent"}}
{"aider_edit": {"@blocks": "b", "autofix": true}, "register": "ed"}
{"command": "just lint", "when": "ed.changed", "changed_when": false}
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
  a newer `.py`, then touch the cache directory.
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

For quick edits, use fast checks (`just check`, `just lint`, or one
targeted test file) instead of the full suite. Run the full test suite
once before finishing:

```sh
python3 -m unittest discover -s tests -v
```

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
