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

# run only unit tests related to changed files (or explicit test paths)
test *args:
    #!/usr/bin/env python3
    import os, re, shutil, subprocess, sys
    from pathlib import Path

    from concurrent.futures import ThreadPoolExecutor

    explicit = [a for a in "{{args}}".split() if a]
    env = dict(os.environ)
    env["PYTHONPATH"] = "tests" + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")

    def run_file(name: str) -> tuple[str, int, str]:
        done = subprocess.run([sys.executable, "-m", "unittest", name], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=False)
        return name, done.returncode, done.stdout

    def run_files(names: list[str]) -> int:
        if len(names) == 1 or any(name.startswith("-") for name in names):
            return subprocess.call([sys.executable, "-m", "unittest", "-v", *names], env=env)
        # build the shared stdlib cache one time, before the files run together
        built = subprocess.call([sys.executable, "-c", "from Py2APK.stdlib_cache import ensure_stdlib_jasmin; ensure_stdlib_jasmin()"], env=env)
        if built != 0:
            return built
        failed = []
        with ThreadPoolExecutor(4) as pool:
            for name, code, output in pool.map(run_file, names):
                print("ok  " if code == 0 else "FAIL", name, flush=True)
                if code != 0:
                    failed.append(name)
                    print(output, flush=True)
        print(f"{len(names)} files, {len(failed)} failed:", " ".join(failed))
        return 1 if failed else 0

    if explicit:
        raise SystemExit(run_files(explicit))

    status = subprocess.check_output(["git", "status", "--porcelain"], text=True)
    changed = [line[3:].split(" -> ")[-1].strip() for line in status.splitlines() if line.strip()]
    selected: list[str] = []
    seen: set[str] = set()
    for p in changed:
        if p.startswith("tests/test_") and p.endswith(".py") and Path(p).is_file():
            if p not in seen:
                seen.add(p)
                selected.append(p)
    py_changed = [p for p in changed if p.endswith(".py") and not p.startswith("tests/") and Path(p).is_file()]
    if py_changed and shutil.which("ripwire"):
        # ripwire needs the changed files, and prints one row for each group of tests
        found = subprocess.run(["ripwire", ".", "--affected=" + ",".join(py_changed), "--legend=dict"], capture_output=True, text=True, check=False)
        if found.returncode != 0:
            raise SystemExit("ripwire --affected failed: " + found.stderr.strip())
        skip = {"tests/test_python_idioms.py", "tests/test_pythonic_types.py", "tests/test_cli_build.py"}
        for tf in re.findall(r"tests/test_\w+\.py", found.stdout):
            if tf not in skip and tf not in seen and Path(tf).is_file():
                seen.add(tf)
                selected.append(tf)
    # ripwire cannot follow the mixins of the compiler, so the idioms cover them
    for p in changed:
        if p.startswith(("Py2APK/compiler_j/", "Py2APK/stdlib", "tests/idioms/")):
            named = f"tests/test_cli_compile_{Path(p).stem}.py"
            for tf in (named, "tests/test_pythonic_types.py"):
                if tf not in seen and Path(tf).is_file():
                    seen.add(tf)
                    selected.append(tf)
    if not selected and py_changed:
        raise SystemExit("No test found for: " + " ".join(py_changed) + "\nName one: just test tests/test_X.py")
    if not selected:
        print("No related unit tests selected.")
        raise SystemExit(0)
    print("Running selected tests:", " ".join(selected), flush=True)
    raise SystemExit(run_files(selected))

# run the full test suite (major releases only; MUST NOT be used for incremental changes)
full-test:
    python3 -m unittest discover -s tests -v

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
