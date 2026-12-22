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

# save normalized Jasmin output of all idioms and templates as a baseline
jasmin-snapshot out=".py2apk/jasmin-baseline.json":
    #!/usr/bin/env python3
    import io, json, re, sys, tempfile, unittest
    from contextlib import redirect_stderr, redirect_stdout
    from pathlib import Path
    sys.path.insert(0, "tests")
    sys.path.insert(0, ".")
    import Py2APK
    print(f"Using Py2APK from {Py2APK.__file__}")
    from test_templates_compile import _template_names, create_template
    from Py2APK.cli_compile import compile_project

    def norm(text: str) -> str:
        text = re.sub(r"\$[A-Za-z_][A-Za-z0-9_]*", "$TMP", text)
        text = re.sub(r"_yielded\d+_\d+", "_yieldedN", text)
        return text

    case = unittest.TestCase()
    snap: dict[str, str] = {}
    idioms = sorted(Path("tests/idioms").glob("*.py"))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "idioms"
        create_template(case, "blank", root)
        src = root / "src"
        for old in src.rglob("*.py"):
            old.unlink()
        for p in idioms:
            d = src / p.stem
            d.mkdir()
            (d / "app.py").write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            rc = compile_project(root)
        if rc != 0:
            raise SystemExit(f"idioms compile failed:\n{buf.getvalue()}")
        jroot = root / ".py2apk" / "j"
        for p in idioms:
            for jf in sorted((jroot / p.stem).rglob("*.j")):
                key = f"idioms/{jf.relative_to(jroot).as_posix()}"
                snap[key] = norm(jf.read_text(encoding="utf-8"))
    for name in _template_names():
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / name
            try:
                create_template(case, name, root)
            except unittest.SkipTest:
                continue
            buf = io.StringIO()
            with redirect_stdout(buf), redirect_stderr(buf):
                rc = compile_project(root)
            if rc != 0:
                raise SystemExit(f"template {name} failed:\n{buf.getvalue()}")
            jroot = root / ".py2apk" / "j"
            for jf in sorted((jroot / "com").rglob("*.j")):
                key = f"templates/{name}/{jf.relative_to(jroot).as_posix()}"
                snap[key] = norm(jf.read_text(encoding="utf-8"))
    out_path = Path("{{out}}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(snap, sort_keys=True), encoding="utf-8")
    print(f"Saved {len(snap)} Jasmin files to {out_path}")

# diff normalized Jasmin output against a saved baseline
jasmin-diff baseline=".py2apk/jasmin-baseline.json" allow="":
    #!/usr/bin/env python3
    import difflib, io, json, re, sys, tempfile, unittest
    from contextlib import redirect_stderr, redirect_stdout
    from pathlib import Path
    sys.path.insert(0, "tests")
    sys.path.insert(0, ".")
    import Py2APK
    print(f"Using Py2APK from {Py2APK.__file__}")
    from test_templates_compile import _template_names, create_template
    from Py2APK.cli_compile import compile_project

    def norm(text: str) -> str:
        text = re.sub(r"\$[A-Za-z_][A-Za-z0-9_]*", "$TMP", text)
        text = re.sub(r"_yielded\d+_\d+", "_yieldedN", text)
        return text

    base_path = Path("{{baseline}}")
    if not base_path.exists():
        raise SystemExit(f"baseline not found: {base_path}")
    base: dict[str, str] = json.loads(base_path.read_text(encoding="utf-8"))
    allowed = {x.strip() for x in "{{allow}}".split(",") if x.strip()}
    base_idioms = sorted({k.split("/")[1] for k in base if k.startswith("idioms/")})
    case = unittest.TestCase()
    curr: dict[str, str] = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "idioms"
        create_template(case, "blank", root)
        src = root / "src"
        for old in src.rglob("*.py"):
            old.unlink()
        for stem in base_idioms:
            p = Path("tests/idioms") / f"{stem}.py"
            if not p.exists():
                continue
            d = src / stem
            d.mkdir()
            (d / "app.py").write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            rc = compile_project(root)
        if rc != 0:
            raise SystemExit(f"idioms compile failed:\n{buf.getvalue()}")
        jroot = root / ".py2apk" / "j"
        for stem in base_idioms:
            for jf in sorted((jroot / stem).rglob("*.j")):
                key = f"idioms/{jf.relative_to(jroot).as_posix()}"
                curr[key] = norm(jf.read_text(encoding="utf-8"))
    for name in _template_names():
        if not any(k.startswith(f"templates/{name}/") for k in base):
            continue
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / name
            try:
                create_template(case, name, root)
            except unittest.SkipTest:
                continue
            buf = io.StringIO()
            with redirect_stdout(buf), redirect_stderr(buf):
                rc = compile_project(root)
            if rc != 0:
                raise SystemExit(f"template {name} failed:\n{buf.getvalue()}")
            jroot = root / ".py2apk" / "j"
            for jf in sorted((jroot / "com").rglob("*.j")):
                key = f"templates/{name}/{jf.relative_to(jroot).as_posix()}"
                curr[key] = norm(jf.read_text(encoding="utf-8"))
    diffs = 0
    allow_hits = 0
    for key in sorted(set(base) | set(curr)):
        b, c = base.get(key, ""), curr.get(key, "")
        if b == c:
            continue
        if any(a in key for a in allowed):
            allow_hits += 1
            print(f"ALLOWLISTED: {key}")
            continue
        diffs += 1
        print(f"DIFF: {key}")
        for line in list(difflib.unified_diff(b.splitlines(), c.splitlines(), fromfile=f"base/{key}", tofile=f"curr/{key}", lineterm=""))[:40]:
            print(line)
    if diffs:
        raise SystemExit(f"{diffs} unexpected Jasmin diff(s) ({allow_hits} allowlisted)")
    print(f"Jasmin diff OK: {len(curr)} files checked ({allow_hits} allowlisted)")
