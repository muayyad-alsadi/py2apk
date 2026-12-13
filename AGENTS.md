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
  run ripwire for the same question. Use another tool only when ripwire
  does not answer it, and say so in your report. Ripwire searches the
  code and the docs of this repo. For more, read
  [docs/agents/ripwire.md](docs/agents/ripwire.md).
  - `ripwire . --recall="<topic>"`: find the doc sections on a topic.
  - `ripwire . --for="<task>"`: find the code a task touches. Add
    `--signatures-only` or `--token-budget=2000` to keep it short.
  - `ripwire . --callers=SYM` and `--callees=SYM`: one hop up or down.
  - `ripwire . --impact=SYM`: the blast radius, before you change SYM.
- Agents MUST make all file creates, edits, refactors, and deletes
  through `.agents/ap.py <<'YML'`. Do not fall back to native file-edit
  or `rm` tools unless `ap.py` itself fails to run; if you depart, quote
  the error in your report. See
  [docs/agents/ansible.md](docs/agents/ansible.md) for details and `just
  roles` for available roles.
  - **One round trip:** put all related edits, deletes, and validations in
    one batch.
  - **Safe deletes:** MUST use `file: {path: P, state: absent}`, never
    `rm -rf`.
  - **Literal edits (fast, in-process):** use the `- text_replace:`
    action directly (`old_text`/`new_text` with `!unsafe` for short,
    unindented edits; `new_text: ""` deletes a block; `old`/`new` files +
    `--cleanup "$d"` for large or indented multi-line blocks). Note that
    YAML `|2` strips 2 spaces past the parent key, so add leading code
    spaces on top of that—or use `old`/`new` files instead of counting
    spaces. `text_replace` runs in-process (~0.8 s), fails loudly on 0 or
    2+ matches (printing an indent-shift hint when only indentation
    differs), and supports `validate: 'python3 -m py_compile %s'` before
    atomic write.
  - **Python refactors:** use `py_refactor` (`rename`, `move`, `signature`,
    `extract`, `inline`, `imports`, `use_function`, `local_to_field`,
    `introduce_factory`) and `py_restructure` (`pattern` -> `goal`).
  - **Validate vs `--verify`:** always pass `validate: 'python3 -m py_compile %s'`
    on `.py` `copy` and `text_replace` tasks (catches syntax errors before
    tests). Pass `--verify` when a batch includes `lineinfile`,
    `blockinfile`, `replace`, or AST refactors (`py_refactor`,
    `py_restructure`); plain `.agents/ap.py <<'YML'` is enough for pure
    `copy`/`text_replace`/`file` batches. During `--verify` pass 2, `ap.py`
    automatically skips `assert` and read-only (`changed_when: false`)
    `command`/`shell` tasks so they run only once.

```bash
# Fast literal Python edit + delete (in-process text_replace + py_compile)
.agents/ap.py <<'YML'
- text_replace:
    validate: 'python3 -m py_compile %s'
    edits:
      - path: Py2APK/cli_build.py
        old_text: !unsafe 'return err'
        new_text: !unsafe 'return f"build: {err}"'
      - path: README.md
        old_text: !unsafe "## Draft\n"
        new_text: ""
YML

# Stateful batch (lineinfile, blockinfile, refactors): use --verify
.agents/ap.py --verify <<'YML'
- copy:
    dest: Py2APK/notes.py
    force: false
    validate: 'python3 -m py_compile %s'
    content: !unsafe |2
      """Notes helper."""
      PORT = 8080
  register: created
- text_replace:
    validate: 'python3 -m py_compile %s'
    edits:
      - path: Py2APK/cli_build.py
        old_text: !unsafe 'return err'
        new_text: !unsafe 'return f"build: {err}"'
- lineinfile: {path: .env, regexp: '^PORT=', line: 'PORT=8080', create: true}
- blockinfile:
    path: README.md
    marker: '<!-- {mark} ap: notes -->'
    insertafter: EOF
    block: !unsafe |2
      ## Notes
- include_role: {name: py_refactor}
  vars: {op: rename, path: Py2APK/cli_build.py, symbol: 'run_build:apk', to: apk_path}
- include_role: {name: py_restructure}
  vars: {pattern: 'legacy_add(${a}, ${b})', goal: '(${a} + ${b})'}
- file: {path: tmp/old.txt, state: absent}
- debug: {msg: "skipped optional step"}
  when: false
  register: optional_step
- assert:
    that:
      - "created.changed or 'PORT = 8080' in lookup('file', 'Py2APK/notes.py')"
      - "'build: {err}' in lookup('file', 'Py2APK/cli_build.py')"
      - "optional_step is skipped"
    fail_msg: batch result mismatch
  when: not ansible_check_mode
YML
```

  - **Secondary — escaping & mixing Ansible variables:** when a task uses
    inline `replace`/`lineinfile` or mixes Ansible vars with literal
    `{{ }}`:
    - Pure literal code (no Ansible vars): wrap with `!unsafe '...'` or
      `!unsafe |2`. For `replace`, escape with `regex_escape` and double
      backslashes.
    - Ansible vars + literal `{{ }}`: never use `!unsafe`; use
      `{% raw %}...{% endraw %}` (short) or `template` with
      `variable_start_string: '[['` / `variable_end_string: ']]'`.

```bash
.agents/ap.py --verify -e "port=8080" <<'YML'
- lineinfile:
    path: config.tmpl
    search_string: !unsafe 'host={{ .Host }}'
    line: "host={% raw %}{{ .Host }}{% endraw %}:{{ port }}"
- replace:
    path: Py2APK/example.py
    regexp: '{{ old | regex_escape }}'
    replace: '{{ new.replace("\\", "\\\\") }}'
  vars:
    old: !unsafe 'fmt = "a\\nb"'
    new: !unsafe 'fmt = "a\\r\\nb"'
YML
```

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
`build` uses `cli_build.py` to run compile, Jasmin, D8, apktool, and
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
Python AST -> Jasmin (.j) -> jasmin.jar -> .class -> d8.jar -> .dex -> apktool -> .apk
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
