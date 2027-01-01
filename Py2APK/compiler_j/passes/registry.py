"""Shared AST pass context and processor registry."""

from __future__ import annotations

import ast
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import NoReturn

from Py2APK.compiler_j.types import JasminCompilerError


def _module_has_import(tree: ast.Module | None, module: str, name: str) -> bool:
    if tree is None:
        return False
    for stmt in tree.body:
        if (
            isinstance(stmt, ast.ImportFrom)
            and stmt.module == module
            and any(alias.name == name and alias.asname is None for alias in stmt.names)
        ):
            return True
    return False


@dataclass
class Ctx:
    """State shared with AST processors during pass 2."""

    source: Path | None = None
    module: ast.Module | None = None
    in_async_function: bool = False
    enclosing_class: ast.ClassDef | None = None
    func_stack: list[ast.FunctionDef | ast.AsyncFunctionDef] = field(
        default_factory=list
    )
    parents: list[tuple[ast.AST, str]] = field(default_factory=list)
    processor: str = ""
    _counter: int = 0
    box_classes: dict[str, str] = field(default_factory=dict)
    global_names: frozenset[str] = frozenset()
    global_boxes: dict[str, str] = field(default_factory=dict)
    global_boxed: dict[str, str] = field(default_factory=dict)
    str_constants: dict[str, str] = field(default_factory=dict)
    _added_top_level: list[ast.stmt] = field(default_factory=list)
    _added_imports: list[tuple[str, str]] = field(default_factory=list)

    @property
    def enclosing_function(self) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
        """Return the innermost enclosing function, or ``None`` at module scope."""
        return self.func_stack[-1] if self.func_stack else None

    @property
    def parent(self) -> tuple[ast.AST, str] | None:
        """Return ``(parent_node, field_name)`` for the current node."""
        return self.parents[-1] if self.parents else None

    def add_top_level(self, stmt: ast.stmt) -> None:
        """Queue ``stmt`` to be appended to the module after the pass-2 walk."""
        self._added_top_level.append(stmt)

    def ensure_import(self, module: str, name: str) -> None:
        """Queue ``from <module> import <name>`` if not already in the module."""
        key = (module, name)
        if key in self._added_imports or _module_has_import(self.module, module, name):
            return
        self._added_imports.append(key)

    def new_name(self, prefix: str = "held") -> str:
        """Return a fresh synthetic name that no user can write."""
        self._counter += 1
        return f"${prefix}{self._counter}"

    def error(self, node: ast.AST, msg: str) -> NoReturn:
        """Raise a compiler error naming the user line and processor."""
        path = str(self.source) if self.source is not None else "<source>"
        line = getattr(node, "lineno", "?")
        tag = f" [{self.processor}]" if self.processor else ""
        raise JasminCompilerError(f"{path}:{line}:{tag} {msg}")


Predicate = Callable[[ast.AST, Ctx], bool]
Transform = Callable[[ast.AST, Ctx], ast.AST | list[ast.stmt]]


@dataclass(frozen=True)
class Processor:
    """One registered AST rewrite."""

    name: str
    is_applicable: Predicate
    process: Transform


_PROCESSORS: list[Processor] = []
_PROCESSOR_NAMES: set[str] = set()
_DISABLED: set[str] = set()


def register_processor(
    name: str,
    is_applicable: Predicate,
    process: Transform,
) -> None:
    """Register one pass-2 processor in execution order."""
    if name in _PROCESSOR_NAMES:
        raise ValueError(f"duplicate processor: {name}")
    _PROCESSOR_NAMES.add(name)
    _PROCESSORS.append(Processor(name, is_applicable, process))


def processor_names() -> tuple[str, ...]:
    """Return the registered processor names in execution order."""
    return tuple(proc.name for proc in _PROCESSORS)


@contextmanager
def processor_off(name: str) -> Generator[None]:
    """Temporarily disable one processor by name."""
    was_disabled = name in _DISABLED
    _DISABLED.add(name)
    try:
        yield
    finally:
        if not was_disabled:
            _DISABLED.discard(name)
