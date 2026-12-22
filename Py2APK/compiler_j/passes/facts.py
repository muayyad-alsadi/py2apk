"""Untyped per-function facts collected in pass 2."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes import Ctx

_FACTS_ATTR = "_py2apk_function_facts"


@dataclass(frozen=True)
class FunctionFacts:
    """Untyped facts computed for one function body during pass 2."""

    non_final: frozenset[str] = frozenset()
    is_async: bool = False


def get_function_facts(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> FunctionFacts:
    """Return the pass-2 facts attached to *node*, or raise an internal error."""
    facts = getattr(node, _FACTS_ATTR, None)
    if isinstance(facts, FunctionFacts):
        return facts
    raise RuntimeError(
        f"missing function_facts on {node.name} "
        "(was pass 2 'function_facts' disabled?)"
    )


def is_function_facts(node: ast.AST, _ctx: Ctx) -> bool:
    """Match any function or async function definition."""
    return isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)


def collect_function_facts(node: ast.AST, _ctx: Ctx) -> ast.AST:
    """Attach untyped facts to *node* after all child rewrites have run."""
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return node
    facts = FunctionFacts(
        non_final=frozenset(_non_final_names(node)),
        is_async=isinstance(node, ast.AsyncFunctionDef),
    )
    setattr(node, _FACTS_ATTR, facts)
    return node


def _non_final_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """Return locals that a nested lambda must not capture."""
    parameters = _parameter_names(node)
    counts: dict[str, int] = {}
    looped: set[str] = set()
    for statement in node.body:
        _walk_assignments(statement, in_loop=False, counts=counts, looped=looped)
    chosen = {name for name, count in counts.items() if count > 1}
    chosen.update(looped)
    chosen.update(name for name in parameters if counts.get(name, 0) > 0)
    return chosen


def _parameter_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    names = {arg.arg for arg in node.args.args}
    names.update(arg.arg for arg in node.args.posonlyargs)
    names.update(arg.arg for arg in node.args.kwonlyargs)
    if node.args.vararg is not None:
        names.add(node.args.vararg.arg)
    if node.args.kwarg is not None:
        names.add(node.args.kwarg.arg)
    return names


def _walk_assignments(
    node: ast.AST,
    *,
    in_loop: bool,
    counts: dict[str, int],
    looped: set[str],
) -> None:
    if isinstance(
        node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda
    ):
        return
    if isinstance(node, ast.For | ast.AsyncFor):
        _note_targets(node.target, in_loop=True, counts=counts, looped=looped)
        _walk_assignments(node.iter, in_loop=in_loop, counts=counts, looped=looped)
        for child in (*node.body, *node.orelse):
            _walk_assignments(child, in_loop=True, counts=counts, looped=looped)
        return
    if isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp):
        in_loop = True
    if isinstance(node, ast.While):
        _walk_assignments(node.test, in_loop=True, counts=counts, looped=looped)
        for child in (*node.body, *node.orelse):
            _walk_assignments(child, in_loop=True, counts=counts, looped=looped)
        return
    if isinstance(node, ast.Assign):
        for target in node.targets:
            _note_targets(target, in_loop=in_loop, counts=counts, looped=looped)
        _walk_assignments(node.value, in_loop=in_loop, counts=counts, looped=looped)
        return
    if isinstance(node, ast.AnnAssign):
        _note_targets(node.target, in_loop=in_loop, counts=counts, looped=looped)
        if node.value is not None:
            _walk_assignments(node.value, in_loop=in_loop, counts=counts, looped=looped)
        return
    if isinstance(node, ast.AugAssign | ast.NamedExpr):
        _note_targets(node.target, in_loop=in_loop, counts=counts, looped=looped)
        _walk_assignments(node.value, in_loop=in_loop, counts=counts, looped=looped)
        return
    if isinstance(node, ast.With):
        for item in node.items:
            if item.optional_vars is not None:
                _note_targets(
                    item.optional_vars, in_loop=in_loop, counts=counts, looped=looped
                )
            _walk_assignments(
                item.context_expr, in_loop=in_loop, counts=counts, looped=looped
            )
        for child in node.body:
            _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)
        return
    if isinstance(node, ast.ExceptHandler):
        if isinstance(node.name, str):
            _note_name(node.name, in_loop=in_loop, counts=counts, looped=looped)
        for child in node.body:
            _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)
        return
    for child in ast.iter_child_nodes(node):
        _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)


def _note_targets(
    node: ast.AST,
    *,
    in_loop: bool,
    counts: dict[str, int],
    looped: set[str],
) -> None:
    for name in _store_names(node):
        _note_name(name, in_loop=in_loop, counts=counts, looped=looped)


def _note_name(
    name: str,
    *,
    in_loop: bool,
    counts: dict[str, int],
    looped: set[str],
) -> None:
    counts[name] = counts.get(name, 0) + 1
    if in_loop:
        looped.add(name)


def _store_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Tuple | ast.List):
        names: list[str] = []
        for element in node.elts:
            names.extend(_store_names(element))
        return names
    if isinstance(node, ast.Starred):
        return _store_names(node.value)
    return []
