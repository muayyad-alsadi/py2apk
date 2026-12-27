"""The one place that knows which syntax changes a list, and what fills it.

A Python ``list`` is a Java array until something changes it. Then it must be
an ``ArrayList``. Parameters, locals, fields, and captures all ask here what a
change is. Each of them then decides for its own kind of name.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

GROW_METHODS = frozenset(
    {"append", "extend", "insert", "pop", "remove", "clear", "sort", "reverse"}
)
"""The list methods that a Java array cannot have."""


@dataclass(frozen=True)
class Added:
    """One statement that puts an item, or many items, into a container."""

    place: ast.expr
    value: ast.expr
    container: str
    """``list`` or ``set``."""
    spreads: bool
    """``value`` is an iterable of items, not one item."""


_ADD_METHODS = {
    "append": ("list", False),
    "insert": ("list", False),
    "extend": ("list", True),
    "add": ("set", False),
}


def changed_lists(node: ast.AST, *, items: bool = False) -> list[ast.expr]:
    """Return the lists that ``node`` itself changes.

    With ``items``, ``xs[0] = v`` counts too. An array can do that, but the
    caller of a function must see it, so a parameter cannot be a copy.
    """
    if isinstance(node, ast.Call):
        func = node.func
        grows = isinstance(func, ast.Attribute) and func.attr in GROW_METHODS
        return [func.value] if grows and isinstance(func, ast.Attribute) else []
    if isinstance(node, ast.AugAssign):
        if isinstance(node.target, ast.Subscript):
            return [node.target.value] if items else []
        return [node.target]
    if isinstance(node, ast.Delete):
        return _subscripted(node.targets, items=True)
    if isinstance(node, ast.Assign):
        return _subscripted(node.targets, items=items)
    return []


def changed_names(node: ast.AST, *, items: bool = False) -> set[str]:
    """Return the variables among ``changed_lists``."""
    changed = changed_lists(node, items=items)
    return {place.id for place in changed if isinstance(place, ast.Name)}


def _subscripted(targets: list[ast.expr], *, items: bool) -> list[ast.expr]:
    return [
        target.value
        for target in targets
        if isinstance(target, ast.Subscript)
        and (items or isinstance(target.slice, ast.Slice))
    ]


def added_items(node: ast.AST) -> Added | None:
    """Return what ``xs.append(v)``, ``xs += vs``, or a relative adds."""
    if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add):
        return Added(node.target, node.value, "list", spreads=True)
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return None
    found = _ADD_METHODS.get(node.func.attr)
    if found is None or not node.args:
        return None
    container, spreads = found
    return Added(node.func.value, node.args[-1], container, spreads)
