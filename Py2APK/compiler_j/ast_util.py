"""Shared AST helper primitives used by inference, list promotion, and emitters."""

from __future__ import annotations

import ast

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


def _text(node: ast.expr) -> str:
    return ast.unparse(node)


def _subscript(name: str, items: list[ast.expr], origin: ast.AST) -> ast.expr:
    inner = items[0] if len(items) == 1 else ast.Tuple(items, ast.Load())
    made = ast.Subscript(ast.Name(name, ast.Load()), inner, ast.Load())
    return ast.fix_missing_locations(ast.copy_location(made, origin))


_METHOD_KINDS = ("property", "staticmethod")


def method_kind(node: ast.AST) -> str:
    """Return ``property``, ``staticmethod``, ``setter``, ``deleter``, or ``""``."""
    found = getattr(node, "decorator_list", [])
    if len(found) != 1:
        return ""
    decorator = found[0]
    if isinstance(decorator, ast.Name):
        return decorator.id if decorator.id in _METHOD_KINDS else ""
    if (
        isinstance(decorator, ast.Attribute)
        and decorator.attr in {"setter", "deleter"}
        and isinstance(decorator.value, ast.Name)
        and isinstance(node, ast.FunctionDef)
        and decorator.value.id == node.name
    ):
        return decorator.attr
    return ""
