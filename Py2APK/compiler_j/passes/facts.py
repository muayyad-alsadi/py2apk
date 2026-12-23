"""Untyped per-function facts collected in pass 2."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import TYPE_CHECKING

from Py2APK.compiler_j.generic import _is_empty_container
from Py2APK.compiler_j.types import _list_origin

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes import Ctx

_FACTS_ATTR = "_py2apk_function_facts"
_FIELD_LIST_ATTR = "_py2apk_field_list"

GROW_METHODS = frozenset(
    {"append", "extend", "insert", "pop", "remove", "clear", "sort", "reverse"}
)
"""The list methods that a Java array cannot have."""


@dataclass(frozen=True)
class FunctionFacts:
    """Untyped facts computed for one function body during pass 2."""

    non_final: frozenset[str] = frozenset()
    is_async: bool = False
    list_origins: tuple[tuple[str, str], ...] = ()
    list_literals: tuple[tuple[str, ast.List], ...] = ()
    list_mutated: frozenset[str] = frozenset()
    list_escapes: tuple[tuple[ast.Call, str], ...] = ()
    unclear_names: frozenset[str] = frozenset()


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


def is_field_list(node: ast.List) -> bool:
    """Return True when pass 2 marked *node* as an inline field list literal."""
    return bool(getattr(node, _FIELD_LIST_ATTR, False))


def is_function_facts(node: ast.AST, _ctx: Ctx) -> bool:
    """Match any function or async function definition."""
    return isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)


def collect_function_facts(node: ast.AST, _ctx: Ctx) -> ast.AST:
    """Attach untyped facts to *node* after all child rewrites have run."""
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return node
    origins, literals, mutated, escapes = _scan_lists(node.body)
    facts = FunctionFacts(
        non_final=frozenset(_non_final_names(node)),
        is_async=isinstance(node, ast.AsyncFunctionDef),
        list_origins=tuple(origins.items()),
        list_literals=tuple(literals.items()),
        list_mutated=frozenset(mutated),
        list_escapes=tuple(escapes),
        unclear_names=frozenset(_unclear_names(node.body)),
    )
    setattr(node, _FACTS_ATTR, facts)
    return node


def _unclear_names(statements: list[ast.stmt]) -> set[str]:
    """Return the names with ``None``, an empty value, or more values."""
    unclear: set[str] = set()
    seen: set[str] = set()
    for node in ast.walk(ast.Module(statements, [])):
        if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            unclear.add(node.target.id)
        if not isinstance(node, ast.Assign):
            continue
        none = isinstance(node.value, ast.Constant) and node.value.value is None
        for target in node.targets:
            for name in _store_names(target):
                if none or _is_empty_container(node.value) or name in seen:
                    unclear.add(name)
                seen.add(name)
    return unclear


def _scan_lists(
    statements: list[ast.stmt],
) -> tuple[
    dict[str, str],
    dict[str, ast.List],
    set[str],
    list[tuple[ast.Call, str]],
]:
    origins: dict[str, str] = {}
    literals: dict[str, ast.List] = {}
    field_names: set[str] = set()
    appends: set[str] = set()
    captured: set[str] = set()
    escapes: list[tuple[ast.Call, str]] = []
    named: list[ast.stmt] = [
        ast.Assign([node.target], node.value)
        for node in ast.walk(ast.Module(body=statements, type_ignores=[]))
        if isinstance(node, ast.NamedExpr)
    ]
    _note_list_assignments(named + statements, origins, literals, field_names)
    _note_list_uses(statements, origins, appends, captured, escapes)
    mutated: set[str] = set()
    for name in appends | field_names | captured:
        if name in origins:
            mutated.add(_list_origin(name, origins))
    return origins, literals, mutated, escapes


def _nested_stmt_lists(statement: ast.stmt) -> list[list[ast.stmt]]:
    """Return child statement lists of compound control-flow statements."""
    if isinstance(statement, ast.If | ast.While | ast.For | ast.AsyncFor):
        return [statement.body, statement.orelse]
    if isinstance(statement, ast.With | ast.AsyncWith):
        return [statement.body]
    if isinstance(statement, ast.Try):
        return [
            statement.body,
            *(handler.body for handler in statement.handlers),
            statement.orelse,
            statement.finalbody,
        ]
    if isinstance(statement, ast.Match):
        return [case.body for case in statement.cases]
    return []


def _note_list_target(
    statement: ast.stmt,
    origins: dict[str, str],
    literals: dict[str, ast.List],
    field_names: set[str],
) -> None:
    target: ast.expr | None = None
    value: ast.expr | None = None
    if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
        target = statement.targets[0]
        value = statement.value
    elif isinstance(statement, ast.AnnAssign):
        target = statement.target
        value = statement.value
    if target is None or value is None:
        return
    if isinstance(target, ast.Tuple | ast.List):
        for name in _store_names(target):
            _ = origins.setdefault(name, name)
    if isinstance(target, ast.Attribute):
        if isinstance(value, ast.Name):
            field_names.add(value.id)
        elif isinstance(value, ast.List):
            setattr(value, _FIELD_LIST_ATTR, True)
    if isinstance(target, ast.Name) and isinstance(value, ast.List):
        origins[target.id] = target.id
        literals[target.id] = value
    elif (
        isinstance(target, ast.Name)
        and isinstance(value, ast.Name)
        and value.id in origins
    ):
        origins[target.id] = _list_origin(value.id, origins)
    elif isinstance(target, ast.Name):
        origins.setdefault(target.id, target.id)


def _note_list_assignments(
    body: list[ast.stmt],
    origins: dict[str, str],
    literals: dict[str, ast.List],
    field_names: set[str],
) -> None:
    for statement in body:
        nested = _nested_stmt_lists(statement)
        if nested:
            for block in nested:
                _note_list_assignments(block, origins, literals, field_names)
            continue
        _note_list_target(statement, origins, literals, field_names)


def _note_list_uses(
    statements: list[ast.stmt],
    origins: dict[str, str],
    appends: set[str],
    captured: set[str],
    escapes: list[tuple[ast.Call, str]],
) -> None:
    for node in ast.walk(ast.Module(body=statements, type_ignores=[])):
        if isinstance(node, ast.Lambda):
            captured.update(_captured_names(node))
        appends.update(_changed_names(node))
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if isinstance(node.func.value, ast.Name) and node.func.attr in GROW_METHODS:
            appends.add(node.func.value.id)
            continue
        escapes.extend(
            (node, argument.id)
            for argument in node.args
            if isinstance(argument, ast.Name) and argument.id in origins
        )


def _captured_names(node: ast.Lambda) -> set[str]:
    """Return the names that a lambda reads from outside."""
    bound = {arg.arg for arg in node.args.args}
    return {
        inner.id
        for inner in ast.walk(node.body)
        if isinstance(inner, ast.Name)
        and isinstance(inner.ctx, ast.Load)
        and inner.id not in bound
    }


def _changed_names(node: ast.AST) -> set[str]:
    """Return the lists that ``xs += ...``, ``xs[i:j] = ...``, or ``del xs[i]`` changes."""
    if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
        return {node.target.id}
    if isinstance(node, ast.Assign):
        return {
            target.value.id
            for target in node.targets
            if isinstance(target, ast.Subscript)
            and isinstance(target.slice, ast.Slice)
            and isinstance(target.value, ast.Name)
        }
    if not isinstance(node, ast.Delete):
        return set()
    return {
        target.value.id
        for target in node.targets
        if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name)
    }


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
    if isinstance(node, ast.If | ast.Try):
        _walk_branch_assignments(node, in_loop=in_loop, counts=counts, looped=looped)
        return
    if isinstance(node, ast.With):
        _walk_with_assignments(node, in_loop=in_loop, counts=counts, looped=looped)
        return
    if isinstance(node, ast.ExceptHandler):
        if isinstance(node.name, str):
            _note_name(node.name, in_loop=in_loop, counts=counts, looped=looped)
        for child in node.body:
            _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)
        return
    for child in ast.iter_child_nodes(node):
        _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)


def _walk_branch_assignments(
    node: ast.If | ast.Try,
    *,
    in_loop: bool,
    counts: dict[str, int],
    looped: set[str],
) -> None:
    if isinstance(node, ast.If):
        _walk_assignments(node.test, in_loop=in_loop, counts=counts, looped=looped)
        branches: list[list[ast.AST]] = [list(node.body), list(node.orelse)]
        tail: list[ast.AST] = []
    else:
        branches = [[*node.body, *node.orelse], *([h] for h in node.handlers)]
        tail = list(node.finalbody)
    base = dict(counts)
    merged = dict(base)
    for branch in branches:
        counts.clear()
        counts.update(base)
        for child in branch:
            _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)
        for name, count in counts.items():
            merged[name] = max(merged.get(name, 0), count)
    counts.clear()
    counts.update(merged)
    for child in tail:
        _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)


def _walk_with_assignments(
    node: ast.With,
    *,
    in_loop: bool,
    counts: dict[str, int],
    looped: set[str],
) -> None:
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
