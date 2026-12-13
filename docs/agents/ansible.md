# `ap`: act with Ansible tasks

**Make all file creates, edits, Python refactors, and deletes through
`.agents/ap.py <<'YML'`.** Use `- text_replace:` (in-process, ~0.8 s) for
literal edits and `py_refactor` / `py_restructure` for Python refactors.

See [AGENTS.md](../../AGENTS.md) for the repo rules.

## Run, validate, and verify

- **Plain run vs `--verify`:** use `.agents/ap.py <<'YML'` for pure
  `copy`, `text_replace`, and `file` batches (atomic `count == 1` +
  `validate:` already guards them). Use `.agents/ap.py --verify <<'YML'`
  when a batch includes `lineinfile`, `blockinfile`, `replace`, or AST
  refactors (`--verify` reruns `--check` in the same process, automatically
  skipping `assert` and read-only `changed_when: false` `command`/`shell`
  tasks, and fails with exit 2 if anything still changes).
- **Quote the tag:** always use `<<'YML'` so the shell does not expand
  `$` or backticks.
- **Flags:** `--check --diff` (preview), `-e k=v` (vars), `--cleanup "$d"`
  (deletes temp dir `$d` when done), or `.agents/ap.py site.yml`.
- **Safe deletes:** use `file: {path: P, state: absent}`, never `rm -rf`.
- **Always validate Python files:** pass `validate: 'python3 -m py_compile %s'`
  on `.py` `copy` and `text_replace` tasks (and `python3 -m json.tool %s`
  / `xmllint --noout %s` for JSON/XML). Failed validation rolls back
  before touching the target file.

<!-- BEGIN ap: roles -->
## Reuse with roles

A role does a job that a few inline tasks cannot do safely. Use one with `include_role` and its vars (see the example in AGENTS.md). `just roles` prints this list; `just roles-doc` writes it here.

Propose a new role when a job repeats, or when it needs care, as `py_refactor` does for Python code. Put it in `.agents/roles/NAME/`: `meta/argument_specs.yml` (a `short_description` and the vars, so `just roles` lists it), `tasks/main.yml`, a helper in `files/`, and `tests/test.yml` (run by `just test-agents`). Ask the user before you add it. When the user agrees, add it, run `just test-agents`, and then run `just roles-doc`.

- `py_refactor`: Refactor Python code across the project with rope. Vars: `docs`?, `lines`?, `op`, `params`?, `path`, `root`?, `symbol`?, `to`?.
- `py_restructure`: Rewrite Python code patterns across the project with rope. Vars: `args`?, `goal`, `imports`?, `paths`?, `pattern`, `root`?.
- `text_replace`: Replace literal text byte for byte (inline or from files); fails on 0 or 2+ matches. Vars: `edits`, `validate`?.
<!-- END ap: roles -->

## Recipes

### 1. Literal edits (`text_replace`)

Use the direct `- text_replace:` action (in-process; skips role and
subprocess overhead). It runs all edits in one atomic batch, validates
modified files before replacing them when `validate:` is set, and reports
`Changed 0` when the new text is already present (otherwise failing loudly
on 0 or 2+ matches).

- **Short, unindented edits:** pass inline `old_text` and `new_text` with
  `!unsafe`. To delete a block, set `new_text: ""` (or `new_text: !unsafe ""`).
- **Large or indented multi-line blocks:** write exact bytes to `$d/1.old`
  and `$d/1.new`, pass `old` and `new`, and add `--cleanup "$d"`. YAML
  `!unsafe |2` strips 2 spaces past the parent key (`old_text:`), so
  leading Python spaces must be added on top of that (`key_col + 2 +
  code_indent`). Use `old`/`new` files instead of counting spaces; on a
  0-match failure, `text_replace` prints an indent-shift hint when
  shifting spaces yields a unique match.

```bash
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
```

### 2. Python refactors (`py_refactor`, `py_restructure`)

Both roles use `rope`, update all callers and imports, support `--check`,
and report `Changed 0` on a second run. Pass symbol names, not offsets:
`func`, `Class`, `Class.method`, `func:var`, or `Class.method:var`.

```bash
.agents/ap.py --verify <<'YML'
- include_role: {name: py_refactor}
  vars: {op: rename, path: Py2APK/cli_build.py, symbol: 'run_build:apk', to: apk_path, docs: true}
- include_role: {name: py_refactor}
  vars: {op: move, path: Py2APK/cli_build.py, symbol: find_jar, to: Py2APK/jars.py}
- include_role: {name: py_refactor}
  vars:
    op: signature
    path: Py2APK/cli_build.py
    symbol: run_build
    params: {add: [{name: verbose, default: 'False'}], remove: [unused], reorder: [project_dir, verbose]}
- include_role: {name: py_refactor}
  vars: {op: extract, path: Py2APK/cli_build.py, lines: '40-55', to: sign_apk}
- include_role: {name: py_refactor}
  vars: {op: inline, path: Py2APK/cli_build.py, symbol: tiny_wrapper}
- include_role: {name: py_refactor}
  vars: {op: imports, path: Py2APK/cli_build.py, to: expand_stars}
- include_role: {name: py_refactor}
  vars: {op: use_function, path: Py2APK/cli_build.py, symbol: norm_path}
- include_role: {name: py_refactor}
  vars: {op: local_to_field, path: Py2APK/cli_build.py, symbol: 'Builder.run:out'}
- include_role: {name: py_refactor}
  vars: {op: introduce_factory, path: Py2APK/cli_build.py, symbol: Builder, to: create}
- include_role: {name: py_restructure}
  vars: {pattern: 'legacy_add(${a}, ${b})', goal: '(${a} + ${b})', paths: [Py2APK/cli_build.py]}
YML
```

### 3. Built-in modules and escaping (secondary)

| Module | Use for |
| --- | --- |
| `copy` | New file (`force: false`, `content: !unsafe \|2`, `validate:`) |
| `lineinfile` | Single key/line (`regexp:` + `line:`, or `search_string:` for literal) |
| `blockinfile` | Managed block (`marker: '<!-- {mark} ap: NAME -->'`, `insertafter:`) |
| `replace` | Regex across all matches (needs `regex_escape` for literal text) |
| `file` | `state: directory\|absent\|link\|touch` |

When mixing Ansible vars with literal `{{ }}` (do not use `!unsafe`):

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
