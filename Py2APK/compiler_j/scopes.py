"""The one place that knows Python scopes: which nodes and names a scope owns.

Every pass asks this module. Do not walk a function by hand to find its names,
its ``yield``, or its nested functions.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field

FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
Comprehension = ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp

_SCOPED = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.Lambda,
    ast.ClassDef,
    ast.comprehension,
)
_LEAVES = (ast.Name, ast.Constant, ast.expr_context, ast.operator, ast.cmpop)
"""Nodes with no child that matters. They are most of a tree."""


@dataclass
class ScopeNames:
    """The names that one scope binds, grouped by how it binds them."""

    params: set[str] = field(default_factory=set)
    stored: set[str] = field(default_factory=set)
    """Names of assignments, loops, ``with``, ``except``, ``match``, and ``del``."""
    walrus: set[str] = field(default_factory=set)
    """The part of ``stored`` that ``:=`` binds."""
    defined: set[str] = field(default_factory=set)
    """Names of nested functions and classes."""
    imported: set[str] = field(default_factory=set)
    globals: set[str] = field(default_factory=set)
    nonlocals: set[str] = field(default_factory=set)

    @property
    def bound(self) -> set[str]:
        """Return each name with a binding here, also a ``global`` one."""
        return self.params | self.stored | self.defined | self.imported

    @property
    def locals(self) -> set[str]:
        """Return the names that belong to this scope, as Python decides."""
        return self.bound - self.globals - self.nonlocals


def own_nodes(roots: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """Yield the nodes of one scope in source order.

    A nested function, class, or lambda is yielded, but its body is not. Its
    default values and decorators run in this scope, so they are yielded.
    """
    pending = list(roots)
    pending.reverse()
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, _LEAVES):
            pending.extend(reversed(_same_scope_children(node)))


def _same_scope_children(node: ast.AST) -> Sequence[ast.AST]:
    """Return the children that run in the scope of ``node`` itself."""
    if not isinstance(node, _SCOPED):
        return list(ast.iter_child_nodes(node))
    if isinstance(node, FunctionNode):
        return [*node.decorator_list, *_defaults(node.args)]
    if isinstance(node, ast.Lambda):
        return _defaults(node.args)
    if isinstance(node, ast.ClassDef):
        return [*node.decorator_list, *node.bases, *node.keywords]
    if isinstance(node, ast.comprehension):
        # The target belongs to the comprehension. A walrus does not.
        return [node.iter, *node.ifs]
    return []


def _defaults(args: ast.arguments) -> list[ast.expr]:
    return [*args.defaults, *(item for item in args.kw_defaults if item is not None)]


def scope_names(roots: Iterable[ast.AST]) -> ScopeNames:
    """Return the names that a block of statements or an expression binds."""
    names = ScopeNames()
    for node in own_nodes(roots):
        _note_binding(node, names)
    return names


def function_names(node: FunctionNode | ast.Lambda) -> ScopeNames:
    """Return the names of a function or a lambda, with its parameters."""
    names = scope_names([node.body] if isinstance(node, ast.Lambda) else node.body)
    names.params.update(arg_names(node.args))
    return names


def _note_binding(node: ast.AST, names: ScopeNames) -> None:
    if isinstance(node, ast.Name):
        if not isinstance(node.ctx, ast.Load):
            names.stored.add(node.id)
    elif isinstance(node, ast.NamedExpr):
        names.walrus.add(node.target.id)
    elif isinstance(node, FunctionNode | ast.ClassDef):
        names.defined.add(node.name)
    elif isinstance(node, ast.Import | ast.ImportFrom):
        names.imported.update(import_name(alias) for alias in node.names)
    elif isinstance(node, ast.Global):
        names.globals.update(node.names)
    elif isinstance(node, ast.Nonlocal):
        names.nonlocals.update(node.names)
    elif isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar):
        if node.name is not None:
            names.stored.add(node.name)
    elif isinstance(node, ast.MatchMapping) and node.rest is not None:
        names.stored.add(node.rest)


def import_name(alias: ast.alias) -> str:
    """Return the name an import binds. ``import a.b`` binds ``a``."""
    return alias.asname or alias.name.split(".")[0]


def has_own_yield(roots: Iterable[ast.AST]) -> bool:
    """Return whether the scope itself has a ``yield``."""
    return any(isinstance(node, ast.Yield | ast.YieldFrom) for node in own_nodes(roots))


def has_own_await(*roots: ast.AST, lowered: bool = False) -> bool:
    """Return whether the scope itself has an ``await``.

    With ``lowered``, the nodes that a pass makes from an ``await`` count too.
    """
    found = (node for node in own_nodes(roots) if isinstance(node, ast.Await))
    return any(lowered or type(node) is ast.Await for node in found)


def arg_names(args: ast.arguments) -> list[str]:
    """Return the names of all parameters, with ``*args`` and ``**kwargs``."""
    names = [a.arg for a in (*args.posonlyargs, *args.args, *args.kwonlyargs)]
    names.extend(a.arg for a in (args.vararg, args.kwarg) if a is not None)
    return names


def store_names(target: ast.AST | None) -> list[str]:
    """Return the names that an assignment target binds, in source order."""
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, ast.Tuple | ast.List):
        return [name for item in target.elts for name in store_names(item)]
    if isinstance(target, ast.Starred):
        return store_names(target.value)
    return []


def comprehension_parts(node: Comprehension) -> list[ast.expr]:
    """Return the result expressions of a comprehension."""
    if isinstance(node, ast.DictComp):
        return [node.key, node.value]
    return [node.elt]
