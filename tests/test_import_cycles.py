"""Verify zero import cycles across Py2APK/ and tests/ (including lazy and TYPE_CHECKING)."""

from __future__ import annotations

import ast
import tempfile
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _module_name_for(path: Path, root: Path, *, package_root: bool) -> str:
    rel = path.relative_to(root).with_suffix("")
    parts = list(rel.parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    if package_root:
        return ".".join(parts)
    return ".".join(parts)


def _collect_modules(
    repo_root: Path,
) -> tuple[dict[str, Path], set[str]]:
    modules: dict[str, Path] = {}
    packages: set[str] = set()

    pkg_dir = repo_root / "Py2APK"
    if pkg_dir.is_dir():
        for path in sorted(pkg_dir.rglob("*.py")):
            mod = _module_name_for(path, repo_root, package_root=True)
            modules[mod] = path
            if path.name == "__init__.py":
                packages.add(mod)

    tests_dir = repo_root / "tests"
    if tests_dir.is_dir():
        for path in sorted(tests_dir.glob("*.py")):
            mod = _module_name_for(path, tests_dir, package_root=False)
            modules[mod] = path

    return modules, packages


def _resolve_from(
    current_mod: str,
    is_pkg: bool,
    module: str | None,
    level: int,
) -> str:
    if level == 0:
        return module or ""
    parts = current_mod.split(".")
    base = parts if is_pkg else parts[:-1]
    up = level - 1
    prefix = base[:-up] if up > 0 else base
    if module:
        return ".".join([*prefix, *module.split(".")])
    return ".".join(prefix)


def _add_with_parent_packages(
    current_mod: str,
    targets: set[str],
    name: str,
    modules: dict[str, Path],
    packages: set[str],
) -> None:
    parts = name.split(".")
    for idx in range(1, len(parts)):
        parent = ".".join(parts[:idx])
        if current_mod == parent or current_mod.startswith(f"{parent}."):
            continue
        if parent in packages and parent in modules:
            targets.add(parent)
    if name in modules:
        targets.add(name)


def _add_import_from_edges(
    mod: str,
    is_pkg: bool,
    node: ast.ImportFrom,
    edges: set[str],
    modules: dict[str, Path],
    packages: set[str],
) -> None:
    base = _resolve_from(mod, is_pkg, node.module, node.level)
    for alias in node.names:
        if alias.name == "*":
            if base:
                _add_with_parent_packages(mod, edges, base, modules, packages)
            continue
        candidate = f"{base}.{alias.name}" if base else alias.name
        target = candidate if candidate in modules else base
        if target:
            _add_with_parent_packages(mod, edges, target, modules, packages)


def _build_import_graph(repo_root: Path) -> dict[str, set[str]]:
    """Build directed import graph including top-level, lazy, TYPE_CHECKING, and __init__ edges."""
    modules, packages = _collect_modules(repo_root)
    graph: dict[str, set[str]] = {mod: set() for mod in modules}

    for mod, path in modules.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        is_pkg = mod in packages
        edges = graph[mod]
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    _add_with_parent_packages(mod, edges, alias.name, modules, packages)
            elif isinstance(node, ast.ImportFrom):
                _add_import_from_edges(mod, is_pkg, node, edges, modules, packages)
        edges.discard(mod)

    return graph


def _find_cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    """Return all strongly connected components representing import cycles."""
    index = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    cycles: list[list[str]] = []

    def strongconnect(node: str) -> None:
        nonlocal index
        indices[node] = index
        lowlink[node] = index
        index += 1
        stack.append(node)
        on_stack.add(node)

        for nxt in sorted(graph.get(node, ())):
            if nxt not in indices:
                strongconnect(nxt)
                lowlink[node] = min(lowlink[node], lowlink[nxt])
            elif nxt in on_stack:
                lowlink[node] = min(lowlink[node], indices[nxt])

        if lowlink[node] == indices[node]:
            comp: list[str] = []
            while True:
                member = stack.pop()
                on_stack.remove(member)
                comp.append(member)
                if member == node:
                    break
            if len(comp) > 1:
                cycles.append(sorted(comp))

    for node in sorted(graph):
        if node not in indices:
            strongconnect(node)
    return sorted(cycles)


_CYCLE_CASES: tuple[tuple[str, dict[str, str], list[list[str]]], ...] = (
            (
                "top_level",
                {
                    "Py2APK/__init__.py": "",
                    "Py2APK/a.py": "import Py2APK.b\n",
                    "Py2APK/b.py": "import Py2APK.a\n",
                },
                [["Py2APK.a", "Py2APK.b"]],
            ),
            (
                "lazy_import",
                {
                    "Py2APK/__init__.py": "",
                    "Py2APK/a.py": "def f() -> None:\n    from Py2APK import b\n",
                    "Py2APK/b.py": "from Py2APK import a\n",
                },
                [["Py2APK.a", "Py2APK.b"]],
            ),
            (
                "type_checking",
                {
                    "Py2APK/__init__.py": "",
                    "Py2APK/a.py": (
                        "from typing import TYPE_CHECKING\n"
                        "if TYPE_CHECKING:\n"
                        "    from Py2APK import b\n"
                    ),
                    "Py2APK/b.py": "import Py2APK.a\n",
                },
                [["Py2APK.a", "Py2APK.b"]],
            ),
            (
                "package_init_hidden_cycle",
                {
                    "Py2APK/__init__.py": "",
                    "Py2APK/sub/__init__.py": "from Py2APK import types\n",
                    "Py2APK/sub/leaf.py": "X = 1\n",
                    "Py2APK/types.py": "from Py2APK.sub.leaf import X\n",
                },
                [["Py2APK.sub", "Py2APK.types"]],
            ),
            (
                "acyclic_passes",
                {
                    "Py2APK/__init__.py": "from Py2APK import entry\n",
                    "Py2APK/reg.py": "X = 1\n",
                    "Py2APK/p1.py": "from Py2APK.reg import X\n",
                    "Py2APK/entry.py": "from Py2APK import p1, reg\n",
                },
                [],
            ),
)


class ImportCycleTests(unittest.TestCase):
    def test_zero_import_cycles_in_repo(self) -> None:
        graph = _build_import_graph(_REPO_ROOT)
        cycles = _find_cycles(graph)
        self.assertEqual(
            cycles,
            [],
            f"Found {len(cycles)} import cycle(s): {cycles}",
        )

    def test_detector_catches_top_level_lazy_type_checking_and_init_cycles(
        self,
    ) -> None:
        for label, files, expected in _CYCLE_CASES:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                for rel, content in files.items():
                    path = root / rel
                    path.parent.mkdir(parents=True, exist_ok=True)
                    _ = path.write_text(content, encoding="utf-8")
                self.assertEqual(_find_cycles(_build_import_graph(root)), expected)


if __name__ == "__main__":
    unittest.main()
