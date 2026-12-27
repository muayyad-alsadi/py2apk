"""Shared AST helper primitives used by inference, list promotion, and emitters."""

from __future__ import annotations

import ast
from collections.abc import Iterator

_Function = ast.FunctionDef | ast.AsyncFunctionDef

_ERRORS = frozenset(
    {
        "Exception",
        "BaseException",
        "LookupError",
        "OverflowError",
        "ValueError",
        "RuntimeError",
        "KeyError",
        "IndexError",
        "TypeError",
        "OSError",
        "AssertionError",
        "NotImplementedError",
        "GeneratorExit",
        "ExceptionGroup",
        "EOFError",
    }
)


def _is_none(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _own_nodes(body: list[ast.stmt]) -> Iterator[ast.AST]:
    """Yield the nodes of a function, without its inner functions."""
    pending: list[ast.AST] = list(reversed(body))
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, _Function | ast.Lambda | ast.ClassDef):
            pending.extend(reversed(list(ast.iter_child_nodes(node))))


def _text(node: ast.expr) -> str:
    return ast.unparse(node)


def _subscript(name: str, items: list[ast.expr], origin: ast.AST) -> ast.expr:
    inner = items[0] if len(items) == 1 else ast.Tuple(items, ast.Load())
    made = ast.Subscript(ast.Name(name, ast.Load()), inner, ast.Load())
    return ast.fix_missing_locations(ast.copy_location(made, origin))


_METHOD_KINDS = ("property", "staticmethod")


def method_kind(node: ast.AST) -> str:
    """Return ``property``, ``staticmethod``, ``setter``, or an empty string."""
    found = getattr(node, "decorator_list", [])
    if len(found) != 1:
        return ""
    decorator = found[0]
    if isinstance(decorator, ast.Name):
        return decorator.id if decorator.id in _METHOD_KINDS else ""
    if (
        isinstance(decorator, ast.Attribute)
        and decorator.attr == "setter"
        and isinstance(decorator.value, ast.Name)
        and isinstance(node, ast.FunctionDef)
        and decorator.value.id == node.name
    ):
        return "setter"
    return ""
