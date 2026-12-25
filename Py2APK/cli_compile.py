# pyright: reportMissingModuleSource=false

"""Incremental source discovery for the Py2APK compiler pipeline."""

from __future__ import annotations

import ast
import hashlib
import json
import shutil
import sys
from collections import deque
from collections.abc import Iterator
from pathlib import Path

from tqdm.auto import tqdm

from Py2APK.cli_fetch_platform import min_sdk
from Py2APK.compiler_j import (
    JasminCompilerError,
    LocalType,
    compile_py2j,
    index_project_types,
)
from Py2APK.compiler_j.infer import function_list_param_facts, method_kind
from Py2APK.compiler_j.types import Target
from Py2APK.jar_index import JarCatalog, missing_jar
from Py2APK.module_resolve import resolve_module, stdlib_root
from Py2APK.stdlib_cache import (
    cached_jasmin,
    ensure_stdlib_jasmin,
    stamp_matches,
    write_stamp,
)

REQUIRED_PATHS = ("AndroidManifest.xml", "src")
_CACHE_FILENAME = "interface_cache.json"
_CACHE_VERSION = 2
_IGNORED_IMPORTS = frozenset({"__future__", "typing", "collections.abc", "dataclasses"})


def _display_path(path: Path, project_root: Path) -> str:
    relative = path.relative_to(project_root).as_posix()
    return f"./{relative}"


def _jasmin_path(source: Path, source_root: Path, jasmin_root: Path) -> Path:
    relative = source.relative_to(source_root)
    return jasmin_root / relative.with_suffix(".j")


def _output_for(source: Path, project_root: Path, jasmin_root: Path) -> Path:
    from Py2APK.module_resolve import host_stdlib

    source_root = project_root / "src"
    if _is_under(source, source_root):
        return _jasmin_path(source, source_root, jasmin_root)
    for root in (stdlib_root(), host_stdlib()):
        if root is not None and _is_under(source, root):
            return _jasmin_path(source, root, jasmin_root)
    return jasmin_root / f"{source.stem}.j"


def _is_under(path: Path, root: Path) -> bool:
    try:
        _ = path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def _parse_source(source: Path) -> ast.Module | None:
    try:
        return ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    except (OSError, SyntaxError):
        return None


def _import_lines(source: Path) -> list[tuple[str, int]]:
    """Return the name and the line of each module that ``source`` imports."""
    tree = _parse_source(source)
    if tree is None:
        return []
    found: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        names: list[str | None] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names = [node.module]
        line = getattr(node, "lineno", 0)
        found.extend(
            (name, line)
            for name in names
            if name is not None and name not in _IGNORED_IMPORTS
        )
    return found


def _imported_modules(source: Path) -> list[str]:
    return [name for name, _line in _import_lines(source)]


def _import_site(
    failed: Path | None, sources: list[Path], project_root: Path
) -> str:
    """Return the import of the user that leads to ``failed``, as a prefix.

    The result is empty when ``failed`` is a file of the user.
    """
    source_root = project_root / "src"
    if failed is None or _is_under(failed, source_root):
        return ""
    target = failed.resolve()
    for source in sources:
        if not _is_under(source, source_root):
            continue
        for name, line in _import_lines(source):
            found = resolve_module(name, project_root)
            if found is not None and target in _closure([found], project_root):
                return f"{source}:{line}: unsupported import {name}: "
    return ""


def _closure(sources: list[Path], project_root: Path) -> list[Path]:
    pending = list(sources)
    seen: set[Path] = set()
    ordered: list[Path] = []
    while pending:
        source = pending.pop(0).resolve()
        if source in seen or not source.is_file():
            continue
        seen.add(source)
        ordered.append(source)
        for name in _imported_modules(source):
            found = resolve_module(name, project_root)
            if found is not None:
                pending.append(found)
        if _needs_runtime(source):
            helper = stdlib_root() / "py2apk.py"
            if helper.is_file():
                pending.append(helper)
    return ordered


_RUNTIME_NODES = (
    ast.AsyncFor,
    ast.AsyncFunctionDef,
    ast.Await,
    ast.BinOp,
    ast.BoolOp,
    ast.Call,
    ast.Compare,
    ast.For,
    ast.FormattedValue,
    ast.If,
    ast.IfExp,
    ast.Not,
    ast.Subscript,
)


def _needs_runtime(source: Path) -> bool:
    """Return whether the compiler can call a ``py2apk`` helper for ``source``."""
    tree = _parse_source(source)
    if tree is None:
        return False
    return any(isinstance(node, _RUNTIME_NODES) for node in ast.walk(tree))


def compile_project(
    project_root: Path | None = None, *, checked_int: bool = False
) -> int:
    root = Path.cwd() if project_root is None else project_root
    required = [root / relative for relative in REQUIRED_PATHS]
    missing = [path for path in required if not path.exists()]
    if missing:
        for path in missing:
            print(
                f"error: required path does not exist: {_display_path(path, root)}",
                file=sys.stderr,
            )
        return 1

    manifest, source_root = required
    invalid: list[Path] = []
    if not manifest.is_file():
        invalid.append(manifest)
    if not source_root.is_dir():
        invalid.append(source_root)
    if invalid:
        for path in invalid:
            print(
                f"error: required path has the wrong type: {_display_path(path, root)}",
                file=sys.stderr,
            )
        return 1

    jasmin_root = root / ".py2apk" / "j"
    jasmin_root.mkdir(parents=True, exist_ok=True)
    try:
        ensure_stdlib_jasmin()
    except (JasminCompilerError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    try:
        target = Target(_min_api(root), checked_int)
    except (RuntimeError, TypeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    sources = _closure(sorted(source_root.rglob("*.py")), root)
    if sources and not (root / "jars.db").is_file():
        print("error: jars.db is missing. run: py2apk fetch_jars", file=sys.stderr)
        return 1
    absent = missing_jar(root / "jars.db")
    if absent is not None:
        print(f"error: {absent} is missing. run: py2apk fetch_jars", file=sys.stderr)
        return 1
    catalog = (
        JarCatalog.of_project(root / "jars.db") if (root / "jars.db").is_file() else None
    )
    options = " checked-int" if checked_int else ""
    modified = (
        _modified_sources(sources, root, jasmin_root)
        if stamp_matches(jasmin_root, options)
        else list(sources)
    )
    extras = [source for source in sources if not _is_under(source, source_root)]
    compiled = 0
    try:
        project_types = (
            index_project_types(source_root, extras, catalog=catalog)
            if modified
            else {}
        )
        with tqdm(modified, desc="compiling ...") as progress:
            for source in progress:
                progress.set_description(_display_path(source, root) if _is_under(source, root) else source.name)
                _compile_source(source, root, jasmin_root, catalog, project_types, target)
                compiled += 1
    except (JasminCompilerError, OSError) as error:
        site = _import_site(getattr(error, "source", None), sources, root)
        print(f"error: {site}{error}", file=sys.stderr)
        print(f"scanned: {len(sources)}; modified: {len(modified)}; compiled: {compiled}")
        if catalog is not None:
            catalog.close()
        return 1

    if modified:
        _update_interface_cache(sources, modified, root, jasmin_root)
        write_stamp(jasmin_root, options)

    print(
        f"scanned: {len(sources)}; modified: {len(modified)}; compiled: {compiled}"
    )
    if catalog is not None:
        catalog.close()
    return 0


def _cache_path(jasmin_root: Path) -> Path:
    return jasmin_root.parent / _CACHE_FILENAME


def _cache_key(source: Path, project_root: Path) -> str:
    resolved = source.resolve()
    if _is_under(resolved, project_root):
        return resolved.relative_to(project_root.resolve()).as_posix()
    return resolved.as_posix()


def _load_interface_cache(jasmin_root: Path) -> dict[str, dict[str, object]]:
    path = _cache_path(jasmin_root)
    if not path.is_file():
        return {}
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError, TypeError):
        return {}
    if not isinstance(data, dict) or data.get("version") != _CACHE_VERSION:
        return {}
    modules = data.get("modules")
    if not isinstance(modules, dict):
        return {}
    return {
        key: value
        for key, value in modules.items()
        if isinstance(key, str) and isinstance(value, dict)
    }


def _save_interface_cache(
    jasmin_root: Path,
    modules: dict[str, dict[str, object]],
) -> None:
    path = _cache_path(jasmin_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": _CACHE_VERSION, "modules": modules}
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)


def _walk_own_body(body: list[ast.stmt]) -> Iterator[ast.AST]:
    pending: list[ast.AST] = list(body)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        yield node
        pending.extend(ast.iter_child_nodes(node))


def _init_self_attrs(body: list[ast.stmt]) -> list[str]:
    attrs: set[str] = set()
    for node in _walk_own_body(body):
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Attribute)
            and isinstance(node.target.value, ast.Name)
            and node.target.value.id == "self"
        ):
            ann = ast.dump(node.annotation, include_attributes=False)
            attrs.add(f"{node.target.attr}:{ann}")
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if (
                    isinstance(target, ast.Attribute)
                    and isinstance(target.value, ast.Name)
                    and target.value.id == "self"
                ):
                    attrs.add(target.attr)
    return sorted(attrs)


def _function_interface(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    *,
    is_init: bool = False,
    has_self: bool = False,
) -> dict[str, object]:
    is_generator = any(
        isinstance(child, (ast.Yield, ast.YieldFrom))
        for child in _walk_own_body(node.body)
    )
    promoted, forwards, returns_param = function_list_param_facts(
        node, has_self=has_self
    )
    entry: dict[str, object] = {
        "kind": "async_def" if isinstance(node, ast.AsyncFunctionDef) else "def",
        "name": node.name,
        "decorators": [ast.dump(d, include_attributes=False) for d in node.decorator_list],
        "args": ast.dump(node.args, include_attributes=False),
        "returns": ast.dump(node.returns, include_attributes=False) if node.returns is not None else None,
        "generator": is_generator,
        "list_params": sorted(promoted),
        "list_forwards": [list(item) for item in forwards],
        "list_return": returns_param,
    }
    if is_init:
        entry["self_attrs"] = _init_self_attrs(node.body)
    return entry


def _class_interface(node: ast.ClassDef) -> dict[str, object]:
    members: list[object] = []
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            members.append(
                _function_interface(
                    item,
                    is_init=item.name == "__init__",
                    has_self=method_kind(item) != "staticmethod",
                )
            )
        elif isinstance(item, ast.ClassDef):
            members.append(_class_interface(item))
        elif isinstance(item, (ast.AnnAssign, ast.Assign)):
            members.append(ast.dump(item, include_attributes=False))
    return {
        "kind": "class",
        "name": node.name,
        "bases": [ast.dump(b, include_attributes=False) for b in node.bases],
        "keywords": [ast.dump(k, include_attributes=False) for k in node.keywords],
        "decorators": [ast.dump(d, include_attributes=False) for d in node.decorator_list],
        "members": members,
    }


def _module_interface_digest(tree: ast.Module) -> str:
    statements = list(tree.body)
    for statement in tree.body:
        if (
            isinstance(statement, ast.If)
            and isinstance(statement.test, ast.Name)
            and statement.test.id == "TYPE_CHECKING"
        ):
            statements.extend(statement.body)
    items: list[object] = []
    for statement in statements:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            items.append(_function_interface(statement))
        elif isinstance(statement, ast.ClassDef):
            items.append(_class_interface(statement))
        elif isinstance(statement, (ast.AnnAssign, ast.Assign, ast.Import, ast.ImportFrom)):
            items.append(ast.dump(statement, include_attributes=False))
    payload = json.dumps(items, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _relative_base(source: Path, project_root: Path, level: int) -> list[str] | None:
    source_root = project_root / "src"
    if not _is_under(source, source_root):
        return None
    relative = source.resolve().relative_to(source_root.resolve())
    package_parts = list(relative.parent.parts)
    drop = level - 1
    if drop > len(package_parts):
        return None
    return package_parts[: len(package_parts) - drop]


def _import_candidates(node: ast.AST, source: Path, project_root: Path) -> list[str]:
    if isinstance(node, ast.Import):
        return [
            alias.name
            for alias in node.names
            if alias.name not in _IGNORED_IMPORTS
        ]
    if not isinstance(node, ast.ImportFrom):
        return []
    if node.level == 0:
        if node.module in _IGNORED_IMPORTS or node.module is None:
            return []
        candidates = [node.module]
        candidates.extend(
            f"{node.module}.{alias.name}"
            for alias in node.names
            if alias.name != "*"
        )
        return candidates
    base = _relative_base(source, project_root, node.level)
    if base is None:
        return []
    prefix = [*base, *node.module.split(".")] if node.module else list(base)
    candidates = [".".join(prefix)] if prefix else []
    candidates.extend(
        ".".join([*prefix, alias.name])
        for alias in node.names
        if alias.name != "*"
    )
    return candidates


def _resolve_import_targets(
    tree: ast.Module,
    source: Path,
    project_root: Path,
) -> list[str]:
    own_key = _cache_key(source, project_root)
    targets: set[str] = set()
    for node in ast.walk(tree):
        for candidate in _import_candidates(node, source, project_root):
            found = resolve_module(candidate, project_root)
            if found is None:
                continue
            target_key = _cache_key(found, project_root)
            if target_key != own_key:
                targets.add(target_key)
    return sorted(targets)


def _parse_module_info(source: Path, project_root: Path) -> tuple[str | None, list[str]]:
    tree = _parse_source(source)
    if tree is None:
        return None, []
    return _module_interface_digest(tree), _resolve_import_targets(tree, source, project_root)


def _cached_imports(entry: dict[str, object]) -> list[str] | None:
    imports = entry.get("imports")
    if not isinstance(imports, list):
        return None
    if not all(isinstance(item, str) for item in imports):
        return None
    return list(imports)


def _reverse_import_graph(
    sources: list[Path],
    project_root: Path,
    cache: dict[str, dict[str, object]],
    parsed_imports: dict[str, list[str]],
) -> dict[str, list[str]]:
    dependents: dict[str, list[str]] = {}
    for source in sources:
        key = _cache_key(source, project_root)
        imports = parsed_imports.get(key)
        if imports is None:
            cached = cache.get(key)
            imports = _cached_imports(cached) if cached is not None else None
        if imports is None:
            _, imports = _parse_module_info(source, project_root)
        for target in imports:
            dependents.setdefault(target, []).append(key)
    return dependents


def _dependent_keys(
    changed: set[str],
    reverse_imports: dict[str, list[str]],
) -> set[str]:
    visited: set[str] = set()
    queue: deque[str] = deque(changed)
    while queue:
        current = queue.popleft()
        for caller in reverse_imports.get(current, ()):
            if caller in visited or caller in changed:
                continue
            visited.add(caller)
            queue.append(caller)
    return visited


def _update_interface_cache(
    sources: list[Path],
    modified: list[Path],
    project_root: Path,
    jasmin_root: Path,
) -> None:
    cache = _load_interface_cache(jasmin_root)
    modified_keys = {_cache_key(source, project_root) for source in modified}
    updated: dict[str, dict[str, object]] = {}
    for source in sources:
        key = _cache_key(source, project_root)
        if key not in modified_keys and key in cache:
            updated[key] = cache[key]
            continue
        digest, imports = _parse_module_info(source, project_root)
        if digest is not None:
            updated[key] = {"digest": digest, "imports": imports}
    _save_interface_cache(jasmin_root, updated)


def _modified_sources(sources: list[Path], project_root: Path, jasmin_root: Path) -> list[Path]:
    directly_modified: list[Path] = []
    config = project_root / "apktool.yml"
    config_mtime = config.stat().st_mtime_ns if config.is_file() else 0
    for source in tqdm(sources, desc="Scanning sources", unit="source"):
        output = _output_for(source, project_root, jasmin_root)
        stamp = max(source.stat().st_mtime_ns, config_mtime)
        if _is_under(source, stdlib_root()):
            stamp = max(stamp, cached_jasmin(source).stat().st_mtime_ns)
        if not output.is_file() or stamp > output.stat().st_mtime_ns:
            directly_modified.append(source)
    if not directly_modified or len(directly_modified) == len(sources):
        return directly_modified

    cache = _load_interface_cache(jasmin_root)
    parsed_imports: dict[str, list[str]] = {}
    interface_changed: set[str] = set()
    for source in directly_modified:
        key = _cache_key(source, project_root)
        digest, imports = _parse_module_info(source, project_root)
        parsed_imports[key] = imports
        cached_digest = cache.get(key, {}).get("digest")
        if digest is None or digest != cached_digest:
            interface_changed.add(key)
    if not interface_changed:
        return directly_modified

    reverse_imports = _reverse_import_graph(sources, project_root, cache, parsed_imports)
    affected = {_cache_key(source, project_root) for source in directly_modified} | _dependent_keys(
        interface_changed, reverse_imports
    )
    return [source for source in sources if _cache_key(source, project_root) in affected]


def _min_api(root: Path) -> int | None:
    """Return ``minSdkVersion`` from ``apktool.yml``, or ``None`` when there is no config."""
    if not (root / "apktool.yml").is_file():
        return None
    return min_sdk(root)


def _compile_source(
    source: Path,
    project_root: Path,
    jasmin_root: Path,
    catalog: JarCatalog | None,
    project_types: dict[str, LocalType],
    target: Target,
) -> None:
    output = _output_for(source, project_root, jasmin_root)
    if _is_under(source, stdlib_root()):
        _copy_cached(source, output)
        return
    if catalog is None:
        raise JasminCompilerError("jars.db is missing")
    try:
        compile_py2j(source, output, catalog, project_types, target)
    except JasminCompilerError as error:
        raise error.of(source) from None


def _copy_cached(source: Path, output: Path) -> None:
    cached = cached_jasmin(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest = cached.with_suffix(".j.list")
    names = manifest.read_text(encoding="utf-8").splitlines() if manifest.is_file() else [cached.name]
    for name in names:
        own = output.parent / _own_name(name, cached.stem)
        shutil.copyfile(cached.parent / name, own)
        _remove_old_copy(output.parent / name, own)


def _remove_old_copy(old: Path, own: Path) -> None:
    """Remove the copy that an older version wrote without the module name."""
    if old == own or not old.is_file():
        return
    if _class_line(old) == _class_line(own):
        old.unlink()


def _class_line(path: Path) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    return next((line for line in lines if line.startswith((".class", ".interface"))), "")


def _own_name(name: str, module: str) -> str:
    """Put the module in the file name of a class, as in ``re$Match.j``.

    A project can have its own ``Match.py``, and its output is ``Match.j``.
    """
    if name.startswith((f"{module}.", f"{module}$")):
        return name
    return f"{module}${name}"
