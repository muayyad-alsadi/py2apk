"""One scope query for pass 2: does the program give a name its own meaning?"""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING

from Py2APK.compiler_j.scopes import (
    Comprehension,
    FunctionNode,
    ScopeNames,
    arg_names,
    function_names,
    own_nodes,
    scope_names,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from Py2APK.compiler_j.passes.registry import Ctx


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


def is_builtin_call(node: ast.AST, ctx: Ctx, *names: str) -> bool:
    """Return whether ``node`` calls one of the builtins ``names``."""
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in names
        and not is_builtin_shadowed(node.func.id, ctx)
    )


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
    if isinstance(owner, Comprehension):
        child = parents[idx + 1] if idx + 1 < len(parents) else None
        return _comprehension_binds(owner, field_name, child, name) or None
    if field_name != "body":
        return None
    if isinstance(owner, ast.Lambda):
        return (
            name in arg_names(owner.args) or _binds([owner.body], name, module) or None
        )
    if isinstance(owner, FunctionNode):
        return _function_answer(owner, name, module)
    return None


def _function_answer(func: FunctionNode, name: str, module: str | None) -> bool | None:
    """Return ``False`` for ``global name``, and ``None`` to ask the next scope."""
    names = function_names(func)
    if name in names.globals:
        return False
    if name in names.params:
        return True
    return _has_binding(names, func.body, name, module) or None


def _comprehension_binds(
    comp: Comprehension,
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


def _binds(roots: Iterable[ast.AST], name: str, module: str | None = None) -> bool:
    """Return whether the scope that owns ``roots`` binds ``name`` in them."""
    roots = list(roots)
    return _has_binding(scope_names(roots), roots, name, module)


def _has_binding(
    names: ScopeNames, roots: Iterable[ast.AST], name: str, module: str | None
) -> bool:
    if name in names.imported and name not in names.stored | names.defined:
        return module is None or not _only_imports(roots, name, module)
    return name in names.bound


def _only_imports(roots: Iterable[ast.AST], name: str, module: str) -> bool:
    """Return whether ``import module`` is all that binds ``name``."""
    return all(
        isinstance(node, ast.Import) and alias.name == module
        for node in own_nodes(roots)
        if isinstance(node, ast.Import | ast.ImportFrom)
        for alias in node.names
        if (alias.asname or alias.name.split(".")[0]) == name
    )
