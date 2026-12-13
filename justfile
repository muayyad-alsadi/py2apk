set shell := ["bash", "-eu", "-o", "pipefail", "-c"]

# list the recipes
default:
    @just --list --unsorted

# type-check the compiler package and tests
check:
    ty check --error-on-warning Py2APK tests

# lint the repository
lint:
    ruff check .

# build an sdist and wheel, then upload them to PyPI
publish:
    rm -rf dist build *.egg-info
    python3 -m build
    python3 -m twine check dist/*
    python3 -m twine upload dist/*

# BEGIN ap: roles

# the Ansible roles in .agents/roles, one line each: what it does, and its
# vars (? marks an optional var)
roles:
    #!/usr/bin/env bash
    set -euo pipefail
    for d in .agents/roles/*/; do
        ansible-doc -t role -r .agents/roles --json "$(basename "$d")" 2>/dev/null |
            python3 -c 'import json, sys
    for name, doc in json.load(sys.stdin).items():
        m = doc["entry_points"]["main"]
        opts = ", ".join("`%s`%s" % (k, "" if v.get("required") else "?") for k, v in m.get("options", {}).items())
        print("- `%s`: %s Vars: %s." % (name, m["short_description"], opts))'
    done

# write the `just roles` list into docs/agents/ansible.md
roles-doc:
    .agents/ap.py < .agents/roles-doc.yml

# the tests of each role in .agents/roles, and of the agent hooks
test-agents:
    #!/usr/bin/env bash
    set -euo pipefail
    for t in .agents/roles/*/tests/test_*.py; do python3 "$t"; done
    for t in .agents/roles/*/tests/test.yml; do
        out=$(.agents/ap.py < "$t" 2>&1) || { printf '%s\n' "$out"; echo "FAIL $t" >&2; exit 1; }
        echo "ok   $t"
    done
    if [ -f .agents/hooks/test_ripwire_first.py ]; then python3 .agents/hooks/test_ripwire_first.py; fi
# END ap: roles
