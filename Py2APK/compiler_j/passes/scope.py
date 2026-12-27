"""One scope query for pass 2: does the program give a name its own meaning?"""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from Py2APK.compiler_j.passes.registry import Ctx

_FnNode = ast.FunctionDef | ast.AsyncFunctionDef
_CompNode = ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp
_NamedNode = (
    ast.FunctionDef
    | ast.AsyncFunctionDef
    | ast.ClassDef
    | ast.ExceptHandler
    | ast.MatchAs
    | ast.MatchStar
)


def is_bound_locally(name: str, ctx: Ctx, *, module: str | None = None) -> bool:
    """Return whether an enclosing lambda, comprehension, or function binds ``name``.

    ``import module`` under this name does not count when ``module`` is given.
    """
    for answer in _enclosing_answers(name, ctx, module):
        if answer is not None:
            return answer
    return False


def is_builtin_shadowed(name: str, ctx: Ctx) -> bool:
    """Return whether an enclosing scope or the module binds a builtin's name."""
    if is_bound_locally(name, ctx):
        return True
    return ctx.module is not None and _binds(ctx.module.body, name)


def _enclosing_answers(
    name: str, ctx: Ctx, module: str | None
) -> Iterator[bool | None]:
    """Yield the answer of each enclosing scope, innermost first."""
    parents = ctx.parents
    if not parents:
        for func in reversed(ctx.func_stack):
            yield _function_answer(func, name, module)
        return
    for idx in range(len(parents) - 1, -1, -1):
        yield _parent_answer(parents, idx, name, module)


def _parent_answer(
    parents: list[tuple[ast.AST, str]], idx: int, name: str, module: str | None
) -> bool | None:
    owner, field_name = parents[idx]
    if isinstance(owner, _CompNode):
        child = parents[idx + 1] if idx + 1 < len(parents) else None
        return _comprehension_binds(owner, field_name, child, name) or None
    if field_name != "body":
        return None
    if isinstance(owner, ast.Lambda):
        bound = _has_param(owner.args, name) or _binds([owner.body], name, module)
        return bound or None
    if isinstance(owner, _FnNode):
        return _function_answer(owner, name, module)
    return None


def _function_answer(func: _FnNode, name: str, module: str | None) -> bool | None:
    """Return ``False`` for ``global name``, and ``None`` to ask the next scope."""
    if any(
        isinstance(node, ast.Global) and name in node.names
        for node in _scope_nodes(func.body)
    ):
        return False
    return _has_param(func.args, name) or _binds(func.body, name, module) or None


def _comprehension_binds(
    comp: _CompNode,
    field_name: str,
    child: tuple[ast.AST, str] | None,
    name: str,
) -> bool:
    """Return whether a clause that runs before this point binds ``name``."""
    if field_name != "generators":
        return _binds([gen.target for gen in comp.generators], name)
    if child is None:
        return False
    current, current_field = child
    for gen in comp.generators:
        if gen is current:
            return current_field == "ifs" and _binds([gen.target], name)
        if _binds([gen.target], name):
            return True
    return False


def _has_param(args: ast.arguments, name: str) -> bool:
    return any(
        isinstance(node, ast.arg) and node.arg == name
        for node in ast.iter_child_nodes(args)
    )


def _binds(roots: Iterable[ast.AST], name: str, module: str | None = None) -> bool:
    """Return whether the scope that owns ``roots`` binds ``name`` in them."""
    return any(_node_binds(node, name, module) for node in _scope_nodes(roots))


def _node_binds(node: ast.AST, name: str, module: str | None) -> bool:
    if isinstance(node, ast.Name):
        return node.id == name and isinstance(node.ctx, (ast.Store, ast.Del))
    if isinstance(node, _NamedNode):
        return node.name == name
    if isinstance(node, ast.MatchMapping):
        return node.rest == name
    if isinstance(node, ast.Import):
        return any(
            _alias_name(alias) == name and alias.name != module for alias in node.names
        )
    if isinstance(node, ast.ImportFrom):
        return any(_alias_name(alias) == name for alias in node.names)
    return False


def _alias_name(alias: ast.alias) -> str:
    """Return the name an import binds. ``import a.b`` binds ``a``."""
    return alias.asname or alias.name.split(".")[0]


def _scope_nodes(roots: Iterable[ast.AST]) -> Iterator[ast.AST]:
    """Yield the nodes of one scope, without the insides of nested scopes."""
    pending = list(roots)
    while pending:
        node = pending.pop()
        yield node
        pending.extend(_same_scope_children(node))


def _same_scope_children(node: ast.AST) -> Iterable[ast.AST]:
    """Return the children that run in the scope of ``node`` itself."""
    if isinstance(node, _FnNode):
        return [*node.decorator_list, *_defaults(node.args)]
    if isinstance(node, ast.Lambda):
        return _defaults(node.args)
    if isinstance(node, ast.ClassDef):
        return [*node.decorator_list, *node.bases, *node.keywords]
    if isinstance(node, ast.comprehension):
        # The target belongs to the comprehension. A walrus does not.
        return [node.iter, *node.ifs]
    return ast.iter_child_nodes(node)


def _defaults(args: ast.arguments) -> list[ast.expr]:
    return [*args.defaults, *(item for item in args.kw_defaults if item is not None)]
