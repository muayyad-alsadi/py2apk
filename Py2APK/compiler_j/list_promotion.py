"""Fixed-point ``$grown[T]`` list promotion analysis."""

from __future__ import annotations

import ast
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeVar

import Py2APK.compiler_j.ast_util
from Py2APK.compiler_j.ast_util import _ERRORS, _Function
from Py2APK.compiler_j.generic import GROWN_LIST, _is_empty_container

_T = TypeVar("_T")


_GROW_CALLS = frozenset(
    {"append", "extend", "insert", "pop", "remove", "clear", "sort", "reverse"}
)
_PROMOTED_LIST_PARAMS_ATTR = "_py2apk_promoted_list_params"
_PROMOTED_LIST_RETURN_ATTR = "_py2apk_promoted_list_return"


def _is_list_annotation(ann: ast.expr | None) -> bool:
    if not isinstance(ann, ast.Subscript) or not isinstance(ann.value, ast.Name):
        return False
    return ann.value.id in {"list", GROWN_LIST}


def _is_grown_annotation(ann: ast.expr | None) -> bool:
    if not isinstance(ann, ast.Subscript) or not isinstance(ann.value, ast.Name):
        return False
    return ann.value.id == GROWN_LIST


def _is_callable_annotation(ann: ast.expr | None) -> bool:
    if isinstance(ann, ast.Name):
        return ann.id == "Callable"
    return (
        isinstance(ann, ast.Subscript)
        and isinstance(ann.value, ast.Name)
        and ann.value.id == "Callable"
    )


def _regular_param_args(node: _Function, *, has_self: bool) -> list[ast.arg]:
    positional = list(node.args.posonlyargs) + list(node.args.args)
    if has_self and positional:
        positional = positional[1:]
    return positional + list(node.args.kwonlyargs)


def _is_main_entry(node: _Function, regular: list[ast.arg], *, has_self: bool) -> bool:
    if has_self or node.name != "main" or len(regular) != 1:
        return False
    ann = regular[0].annotation
    return ann is not None and Py2APK.compiler_j.ast_util._text(ann) == "list[str]"


def _leaf_exprs(expr: ast.expr) -> list[ast.expr]:
    if isinstance(expr, ast.IfExp):
        return _leaf_exprs(expr.body) + _leaf_exprs(expr.orelse)
    if isinstance(expr, ast.NamedExpr):
        return _leaf_exprs(expr.value)
    return [expr]


def _captured_names(body: list[ast.stmt], candidates: set[str]) -> set[str]:
    if not candidates:
        return set()
    captured: set[str] = set()
    for node in Py2APK.compiler_j.ast_util._own_nodes(body):
        if not isinstance(node, _Function | ast.Lambda):
            continue
        inner_params = {
            arg.arg
            for arg in (
                list(node.args.posonlyargs)
                + list(node.args.args)
                + list(node.args.kwonlyargs)
            )
        }
        if node.args.vararg is not None:
            inner_params.add(node.args.vararg.arg)
        if node.args.kwarg is not None:
            inner_params.add(node.args.kwarg.arg)
        for child in ast.walk(node):
            if (
                isinstance(child, ast.Name)
                and child.id in candidates
                and child.id not in inner_params
            ):
                captured.add(child.id)
    return captured


@dataclass
class _FunctionListFacts:
    param_names: tuple[str, ...]
    list_params: dict[str, int]
    direct_promoted: set[str]
    call_edges: list[tuple[str, ast.expr, int | str]]
    return_calls: list[ast.expr]
    stored_fields: set[str]
    returns_param: bool
    has_list_return: bool
    is_main: bool
    local_types: dict[str, str]


def _annotation_class_name(ann: ast.expr | None) -> str | None:
    if isinstance(ann, ast.Name):
        return ann.id
    if isinstance(ann, ast.Attribute):
        return Py2APK.compiler_j.ast_util._text(ann)
    return None


def _scan_list_call(
    item: ast.Call,
    list_params: dict[str, int],
    callable_vars: set[str],
    direct: set[str],
    call_edges: list[tuple[str, ast.expr, int | str]],
) -> None:
    if (
        isinstance(item.func, ast.Attribute)
        and item.func.attr in _GROW_CALLS
        and isinstance(item.func.value, ast.Name)
        and item.func.value.id in list_params
    ):
        direct.add(item.func.value.id)
    if not list_params:
        return
    is_callable_var = (
        isinstance(item.func, ast.Name) and item.func.id in callable_vars
    )
    for index, arg in enumerate(item.args):
        if isinstance(arg, ast.Name) and arg.id in list_params:
            if is_callable_var:
                direct.add(arg.id)
            else:
                call_edges.append((arg.id, item.func, index))
    for kw in item.keywords:
        if (
            kw.arg is not None
            and isinstance(kw.value, ast.Name)
            and kw.value.id in list_params
        ):
            if is_callable_var:
                direct.add(kw.value.id)
            else:
                call_edges.append((kw.value.id, item.func, kw.arg))


def _scan_list_compare(
    item: ast.Compare, list_params: dict[str, int], direct: set[str]
) -> None:
    left = item.left
    for op, right in zip(item.ops, item.comparators, strict=True):
        if isinstance(op, ast.Is | ast.IsNot) and not (
            Py2APK.compiler_j.ast_util._is_none(left) or Py2APK.compiler_j.ast_util._is_none(right)
        ):
            if isinstance(left, ast.Name) and left.id in list_params:
                direct.add(left.id)
            if isinstance(right, ast.Name) and right.id in list_params:
                direct.add(right.id)
        left = right


def _scan_list_assign(
    item: ast.Assign,
    list_params: dict[str, int],
    local_types: dict[str, str],
    direct: set[str],
    stored_fields: set[str],
) -> None:
    for target in item.targets:
        if (
            isinstance(target, ast.Name)
            and isinstance(item.value, ast.Call)
            and isinstance(item.value.func, ast.Name)
        ):
            local_types.setdefault(target.id, item.value.func.id)
        if (
            isinstance(target, ast.Subscript)
            and isinstance(target.value, ast.Name)
            and target.value.id in list_params
        ):
            direct.add(target.value.id)
    if list_params:
        _check_assign_list_param(
            item.targets, item.value, list_params, direct, stored_fields
        )


def _scan_list_ann_assign(
    item: ast.AnnAssign,
    list_params: dict[str, int],
    callable_vars: set[str],
    local_types: dict[str, str],
    direct: set[str],
    stored_fields: set[str],
) -> None:
    if isinstance(item.target, ast.Name):
        if _is_callable_annotation(item.annotation):
            callable_vars.add(item.target.id)
        cls_name = _annotation_class_name(item.annotation)
        if cls_name is not None:
            local_types[item.target.id] = cls_name
    if item.value is not None and list_params:
        _check_assign_list_param(
            [item.target], item.value, list_params, direct, stored_fields
        )


def _scan_list_aug_assign(
    item: ast.AugAssign, list_params: dict[str, int], direct: set[str]
) -> None:
    if isinstance(item.target, ast.Name) and item.target.id in list_params:
        direct.add(item.target.id)
        return
    if (
        isinstance(item.target, ast.Subscript)
        and isinstance(item.target.value, ast.Name)
        and item.target.value.id in list_params
    ):
        direct.add(item.target.value.id)


def _scan_list_delete(
    item: ast.Delete, list_params: dict[str, int], direct: set[str]
) -> None:
    for target in item.targets:
        if (
            isinstance(target, ast.Subscript)
            and isinstance(target.value, ast.Name)
            and target.value.id in list_params
        ):
            direct.add(target.value.id)


def _scan_list_return(
    value: ast.expr,
    list_params: dict[str, int],
    direct: set[str],
    return_calls: list[ast.expr],
    *,
    has_list_return: bool,
) -> bool:
    returns_param = False
    for leaf in _leaf_exprs(value):
        if isinstance(leaf, ast.Name) and leaf.id in list_params:
            direct.add(leaf.id)
            returns_param = True
        elif isinstance(leaf, ast.Call) and has_list_return:
            return_calls.append(leaf.func)
    return returns_param


def _scan_list_item(
    item: ast.AST,
    *,
    list_params: dict[str, int],
    callable_vars: set[str],
    local_types: dict[str, str],
    direct: set[str],
    stored_fields: set[str],
    call_edges: list[tuple[str, ast.expr, int | str]],
    return_calls: list[ast.expr],
    has_list_return: bool,
) -> bool:
    if isinstance(item, ast.AnnAssign):
        _scan_list_ann_assign(
            item, list_params, callable_vars, local_types, direct, stored_fields
        )
        return False
    if isinstance(item, ast.Assign):
        _scan_list_assign(item, list_params, local_types, direct, stored_fields)
        return False
    if isinstance(item, ast.NamedExpr) and list_params:
        _check_assign_list_param(
            [item.target], item.value, list_params, direct, stored_fields
        )
        return False
    if isinstance(item, ast.AugAssign) and list_params:
        _scan_list_aug_assign(item, list_params, direct)
        return False
    if isinstance(item, ast.Delete) and list_params:
        _scan_list_delete(item, list_params, direct)
        return False
    if isinstance(item, ast.Compare) and list_params:
        _scan_list_compare(item, list_params, direct)
        return False
    if isinstance(item, ast.Return) and item.value is not None:
        return _scan_list_return(
            item.value,
            list_params,
            direct,
            return_calls,
            has_list_return=has_list_return,
        )
    if isinstance(item, ast.Call):
        _scan_list_call(item, list_params, callable_vars, direct, call_edges)
    return False


def _analyze_function_lists(
    node: _Function, *, has_self: bool
) -> _FunctionListFacts:
    regular = _regular_param_args(node, has_self=has_self)
    param_names = tuple(arg.arg for arg in regular)
    list_params: dict[str, int] = {}
    direct: set[str] = set()
    callable_vars: set[str] = set()
    local_types: dict[str, str] = {}
    for index, arg in enumerate(regular):
        if _is_list_annotation(arg.annotation):
            list_params[arg.arg] = index
            if _is_grown_annotation(arg.annotation):
                direct.add(arg.arg)
        if _is_callable_annotation(arg.annotation):
            callable_vars.add(arg.arg)
        cls_name = _annotation_class_name(arg.annotation)
        if cls_name is not None:
            local_types[arg.arg] = cls_name

    is_main = _is_main_entry(node, regular, has_self=has_self)
    has_list_return = _is_list_annotation(node.returns)
    if is_main:
        return _FunctionListFacts(
            param_names=param_names,
            list_params=list_params,
            direct_promoted=set(),
            call_edges=[],
            return_calls=[],
            stored_fields=set(),
            returns_param=False,
            has_list_return=has_list_return,
            is_main=True,
            local_types=local_types,
        )

    own = list(Py2APK.compiler_j.ast_util._own_nodes(node.body))
    if list_params and (
        isinstance(node, ast.AsyncFunctionDef)
        or any(isinstance(item, ast.Yield | ast.YieldFrom) for item in own)
    ):
        direct.update(list_params)

    direct.update(_captured_names(node.body, set(list_params)))

    call_edges: list[tuple[str, ast.expr, int | str]] = []
    return_calls: list[ast.expr] = []
    stored_fields: set[str] = set()
    returns_param = False

    for item in own:
        if _scan_list_item(
            item,
            list_params=list_params,
            callable_vars=callable_vars,
            local_types=local_types,
            direct=direct,
            stored_fields=stored_fields,
            call_edges=call_edges,
            return_calls=return_calls,
            has_list_return=has_list_return,
        ):
            returns_param = True

    return _FunctionListFacts(
        param_names=param_names,
        list_params=list_params,
        direct_promoted=direct,
        call_edges=call_edges,
        return_calls=return_calls,
        stored_fields=stored_fields,
        returns_param=returns_param,
        has_list_return=has_list_return,
        is_main=False,
        local_types=local_types,
    )


def _check_assign_list_param(
    targets: Sequence[ast.expr],
    value: ast.expr,
    list_params: dict[str, int],
    direct: set[str],
    stored_fields: set[str],
) -> None:
    rhs_params = [
        leaf.id
        for leaf in _leaf_exprs(value)
        if isinstance(leaf, ast.Name) and leaf.id in list_params
    ]
    if not rhs_params:
        return
    for target in targets:
        if isinstance(target, ast.Name):
            for param in rhs_params:
                if target.id != param:
                    direct.add(param)
        elif isinstance(target, ast.Attribute):
            direct.update(rhs_params)
            if isinstance(target.value, ast.Name) and target.value.id == "self":
                stored_fields.add(target.attr)
        elif isinstance(target, ast.Subscript):
            direct.update(rhs_params)


def _split_jvm_params(params: str) -> list[str]:
    result: list[str] = []
    i = 0
    while i < len(params):
        start = i
        while i < len(params) and params[i] == "[":
            i += 1
        if i < len(params) and params[i] == "L":
            end = params.find(";", i)
            i = len(params) if end < 0 else end + 1
        else:
            i += 1
        result.append(params[start:i])
    return result


def _java_overrides_method(
    catalog: Any,
    base_internal: str,
    method_name: str,
    param_count: int,
) -> bool:
    if catalog is None or not base_internal:
        return False
    pending: list[str] = [base_internal]
    seen: set[str] = set()
    while pending:
        current = pending.pop()
        if not current or current in seen:
            continue
        seen.add(current)
        methods = catalog.methods_of(current) if hasattr(catalog, "methods_of") else ()
        for m_name, m_params, _m_result, m_is_static in methods:
            if (
                m_name == method_name
                and not m_is_static
                and len(_split_jvm_params(m_params)) == param_count
            ):
                return True
        if hasattr(catalog, "super_of"):
            parent = catalog.super_of(current)
            if parent:
                pending.append(parent)
        if hasattr(catalog, "interfaces_of"):
            pending.extend(iface for iface in catalog.interfaces_of(current) if iface)
    return False


def _resolve_base_internal(
    node: ast.ClassDef, imports: dict[str, str], class_package: str
) -> str | None:
    if len(node.bases) != 1:
        return None
    base = node.bases[0]
    if isinstance(base, ast.Name):
        if base.id in imports:
            return imports[base.id]
        if base.id in _ERRORS or base.id == "object":
            return base.id
        return "/".join(filter(None, (class_package, base.id)))
    if isinstance(base, ast.Attribute):
        return Py2APK.compiler_j.ast_util._text(base).replace(".", "/")
    return None


@dataclass
class _CallableEntry:
    key: tuple[str, str]
    node: _Function
    facts: _FunctionListFacts
    module_internal: str
    class_internal: str | None
    class_node: ast.ClassDef | None
    class_base: str | None
    imports: dict[str, str]
    class_package: str
    has_self: bool
    exempt: bool


def _seed_project_promotions(
    project: dict[str, Any] | None,
) -> tuple[
    dict[tuple[str, str], set[int]],
    dict[tuple[str, str], set[str]],
    set[tuple[str, str]],
    dict[str, str | None],
]:
    proj_indices: dict[tuple[str, str], set[int]] = {}
    proj_names: dict[tuple[str, str], set[str]] = {}
    proj_returns: set[tuple[str, str]] = set()
    proj_bases: dict[str, str | None] = {}
    if not project:
        return proj_indices, proj_names, proj_returns, proj_bases
    for owner, local in project.items():
        proj_bases[owner] = getattr(local, "base", None)
        ctor = getattr(local, "constructor", ())
        ctor_names = getattr(local, "constructor_names", ())
        if ctor:
            c_idx = {
                i
                for i, p in enumerate(ctor)
                if str(p) == "Ljava/util/ArrayList;" or str(p).startswith("arraylist:")
            }
            if c_idx:
                proj_indices[(owner, "__init__")] = c_idx
                proj_names[(owner, "__init__")] = {
                    ctor_names[i] for i in c_idx if i < len(ctor_names)
                }
        for mname, sig in getattr(local, "methods", {}).items():
            m_idx = {
                i
                for i, p in enumerate(sig.parameters)
                if str(p) == "Ljava/util/ArrayList;" or str(p).startswith("arraylist:")
            }
            if m_idx:
                proj_indices[(owner, mname)] = m_idx
                proj_names[(owner, mname)] = {
                    sig.parameter_names[i]
                    for i in m_idx
                    if i < len(sig.parameter_names)
                }
            if str(sig.result) == "Ljava/util/ArrayList;" or str(sig.result).startswith(
                "arraylist:"
            ):
                proj_returns.add((owner, mname))
    return proj_indices, proj_names, proj_returns, proj_bases


def _walk_class_method(
    owner: str,
    method_name: str,
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
) -> tuple[str, str] | None:
    current: str | None = owner
    seen: set[str] = set()
    while current and current not in seen:
        seen.add(current)
        if (current, method_name) in callables or current in proj_bases:
            return (current, method_name)
        current = class_bases.get(current, proj_bases.get(current))
    return None


def _walk_method_list(
    cls_internal: str,
    attr: str,
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
) -> list[tuple[str, str]]:
    found = _walk_class_method(cls_internal, attr, callables, class_bases, proj_bases)
    return [found] if found is not None else []


def _resolve_name_call_targets(
    entry: _CallableEntry,
    name: str,
    callables: dict[tuple[str, str], _CallableEntry],
    proj_bases: dict[str, str | None],
) -> list[tuple[str, str]]:
    targets: list[tuple[str, str]] = []
    if (entry.module_internal, name) in callables:
        targets.append((entry.module_internal, name))
    same_cls = "/".join(filter(None, (entry.class_package, name)))
    if (same_cls, "__init__") in callables or same_cls in proj_bases:
        targets.append((same_cls, "__init__"))
    imported = entry.imports.get(name)
    if not imported:
        return targets
    if (imported, "__init__") in callables or imported in proj_bases:
        targets.append((imported, "__init__"))
    mod, sep, fn = imported.rpartition("/")
    if sep and ((mod, fn) in callables or mod in proj_bases):
        targets.append((mod, fn))
    return targets


def _resolve_attr_call_targets(
    entry: _CallableEntry,
    recv: ast.expr,
    attr: str,
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
) -> list[tuple[str, str]]:
    if isinstance(recv, ast.Name) and recv.id == "self" and entry.class_internal:
        return _walk_method_list(
            entry.class_internal, attr, callables, class_bases, proj_bases
        )
    if (
        isinstance(recv, ast.Call)
        and isinstance(recv.func, ast.Name)
        and recv.func.id == "super"
        and entry.class_base
    ):
        return _walk_method_list(
            entry.class_base, attr, callables, class_bases, proj_bases
        )
    if not isinstance(recv, ast.Name):
        return []
    mod = entry.imports.get(f"__mod__:{recv.id}") or entry.imports.get(recv.id)
    if mod and ((mod, attr) in callables or mod in proj_bases):
        return [(mod, attr)]
    cls_name = entry.facts.local_types.get(recv.id) or recv.id
    cls_internal = entry.imports.get(cls_name) or "/".join(
        filter(None, (entry.class_package, cls_name))
    )
    return _walk_method_list(cls_internal, attr, callables, class_bases, proj_bases)


def _resolve_call_targets(
    entry: _CallableEntry,
    callee_expr: ast.expr,
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
) -> list[tuple[str, str]]:
    if isinstance(callee_expr, ast.Name):
        return _resolve_name_call_targets(entry, callee_expr.id, callables, proj_bases)
    if isinstance(callee_expr, ast.Attribute):
        return _resolve_attr_call_targets(
            entry, callee_expr.value, callee_expr.attr, callables, class_bases, proj_bases
        )
    return []


def _collect_class_callables(
    stmt: ast.ClassDef,
    mod_internal: str,
    mod_imports: dict[str, str],
    class_pkg: str,
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    class_nodes: dict[str, ast.ClassDef],
) -> None:
    cls_internal = "/".join(filter(None, (class_pkg, stmt.name)))
    base_internal = _resolve_base_internal(stmt, mod_imports, class_pkg)
    class_bases[cls_internal] = base_internal
    class_nodes[cls_internal] = stmt
    for item in stmt.body:
        if not isinstance(item, _Function):
            continue
        kind = Py2APK.compiler_j.ast_util.method_kind(item)
        has_self = kind != "staticmethod"
        facts = _analyze_function_lists(item, has_self=has_self)
        key = (cls_internal, item.name)
        callables[key] = _CallableEntry(
            key=key,
            node=item,
            facts=facts,
            module_internal=mod_internal,
            class_internal=cls_internal,
            class_node=stmt,
            class_base=base_internal,
            imports=mod_imports,
            class_package=class_pkg,
            has_self=has_self,
            exempt=facts.is_main,
        )


def _collect_module_callables(
    module_list: list[tuple[str, ast.Module, dict[str, str], str]],
) -> tuple[
    dict[tuple[str, str], _CallableEntry],
    dict[str, str | None],
    dict[str, ast.ClassDef],
]:
    callables: dict[tuple[str, str], _CallableEntry] = {}
    class_bases: dict[str, str | None] = {}
    class_nodes: dict[str, ast.ClassDef] = {}
    for mod_internal, tree, mod_imports, class_pkg in module_list:
        for stmt in tree.body:
            if isinstance(stmt, _Function):
                facts = _analyze_function_lists(stmt, has_self=False)
                key = (mod_internal, stmt.name)
                callables[key] = _CallableEntry(
                    key=key,
                    node=stmt,
                    facts=facts,
                    module_internal=mod_internal,
                    class_internal=None,
                    class_node=None,
                    class_base=None,
                    imports=mod_imports,
                    class_package=class_pkg,
                    has_self=False,
                    exempt=facts.is_main,
                )
            elif isinstance(stmt, ast.ClassDef):
                _collect_class_callables(
                    stmt,
                    mod_internal,
                    mod_imports,
                    class_pkg,
                    callables,
                    class_bases,
                    class_nodes,
                )
    return callables, class_bases, class_nodes


def _is_java_override(
    entry: _CallableEntry,
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
    catalog: Any | None,
) -> bool:
    ancestor = entry.class_base
    seen: set[str] = set()
    while ancestor and ancestor not in seen:
        seen.add(ancestor)
        if ancestor in class_bases:
            ancestor = class_bases[ancestor]
            continue
        if ancestor in proj_bases:
            ancestor = proj_bases[ancestor]
            continue
        return _java_overrides_method(
            catalog, ancestor, entry.node.name, len(entry.facts.param_names)
        )
    return False


def _mark_java_override_exemptions(
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
    catalog: Any | None,
) -> None:
    """Mark Java/Android overrides as exempt (must preserve JVM ``[T`` signature)."""
    for entry in callables.values():
        if entry.exempt or not entry.has_self or entry.class_internal is None:
            continue
        if entry.node.name == "__init__":
            continue
        if _is_java_override(entry, class_bases, proj_bases, catalog):
            entry.exempt = True


def _apply_promotion_results(
    callables: dict[tuple[str, str], _CallableEntry],
    class_nodes: dict[str, ast.ClassDef],
    promoted: dict[tuple[str, str], set[str]],
    promoted_returns: set[tuple[str, str]],
) -> dict[str, set[str]]:
    grown_fields_map: dict[str, set[str]] = {}
    for key, entry in callables.items():
        final_params = frozenset(promoted.get(key, ()))
        final_return = key in promoted_returns
        setattr(entry.node, _PROMOTED_LIST_PARAMS_ATTR, final_params)
        setattr(entry.node, _PROMOTED_LIST_RETURN_ATTR, final_return)
        if entry.class_internal and entry.facts.stored_fields and final_params:
            grown_fields_map.setdefault(entry.class_internal, set()).update(
                entry.facts.stored_fields
            )
    for cls_internal, field_names in grown_fields_map.items():
        cls_node = class_nodes.get(cls_internal)
        if cls_node is not None:
            _mark_grown(cls_node, field_names)
    return grown_fields_map


def compute_promoted_list_params(
    modules: Sequence[tuple[str, ast.Module, dict[str, str], str]] | ast.Module,
    *,
    project: dict[str, Any] | None = None,
    catalog: Any | None = None,
    owner: str = "",
    imports: dict[str, str] | None = None,
) -> PromotedListParams:
    """Compute promoted ``$grown[T]`` parameter and return kinds to a fixed point."""
    if isinstance(modules, ast.Module):
        class_pkg = owner.rpartition("/")[0] if "/" in owner else ""
        module_list: list[tuple[str, ast.Module, dict[str, str], str]] = [
            (owner, modules, dict(imports or {}), class_pkg)
        ]
    else:
        module_list = list(modules)

    proj_indices, proj_names, proj_returns, proj_bases = _seed_project_promotions(
        project
    )
    callables, class_bases, class_nodes = _collect_module_callables(module_list)
    _mark_java_override_exemptions(callables, class_bases, proj_bases, catalog)

    override_edges = _collect_override_edges(callables, class_bases, proj_bases)
    promoted, promoted_returns = _seed_initial_promotions(
        callables, proj_indices, proj_returns
    )
    _propagate_list_promotions(
        callables,
        override_edges,
        class_bases,
        proj_bases,
        proj_indices,
        proj_names,
        proj_returns,
        promoted,
        promoted_returns,
    )
    grown_fields_map = _apply_promotion_results(
        callables, class_nodes, promoted, promoted_returns
    )
    return PromotedListParams(
        params={k: frozenset(v) for k, v in promoted.items() if v},
        returns=frozenset(promoted_returns),
        grown_fields={k: frozenset(v) for k, v in grown_fields_map.items() if v},
    )


def _collect_override_edges(
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
) -> list[tuple[tuple[str, str], tuple[str, str]]]:
    override_edges: list[tuple[tuple[str, str], tuple[str, str]]] = []
    for key, entry in callables.items():
        if entry.exempt or not entry.has_self or entry.node.name == "__init__":
            continue
        ancestor = entry.class_base
        seen_anc: set[str] = set()
        while ancestor and ancestor not in seen_anc:
            seen_anc.add(ancestor)
            parent_key = (ancestor, entry.node.name)
            if parent_key in callables:
                if not callables[parent_key].exempt:
                    override_edges.append((parent_key, key))
                break
            ancestor = class_bases.get(ancestor, proj_bases.get(ancestor))
    return override_edges


def _seed_initial_promotions(
    callables: dict[tuple[str, str], _CallableEntry],
    proj_indices: dict[tuple[str, str], set[int]],
    proj_returns: set[tuple[str, str]],
) -> tuple[dict[tuple[str, str], set[str]], set[tuple[str, str]]]:
    promoted: dict[tuple[str, str], set[str]] = {}
    promoted_returns: set[tuple[str, str]] = set()
    for key, entry in callables.items():
        if entry.exempt:
            promoted[key] = set()
            continue
        initial = set(entry.facts.direct_promoted)
        if key in proj_indices:
            for idx in proj_indices[key]:
                if idx < len(entry.facts.param_names):
                    pname = entry.facts.param_names[idx]
                    if pname in entry.facts.list_params:
                        initial.add(pname)
        promoted[key] = initial
        if entry.facts.has_list_return and (
            entry.facts.returns_param or key in proj_returns
        ):
            promoted_returns.add(key)
    return promoted, promoted_returns


def _propagate_list_promotions(
    callables: dict[tuple[str, str], _CallableEntry],
    override_edges: list[tuple[tuple[str, str], tuple[str, str]]],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
    proj_indices: dict[tuple[str, str], set[int]],
    proj_names: dict[tuple[str, str], set[str]],
    proj_returns: set[tuple[str, str]],
    promoted: dict[tuple[str, str], set[str]],
    promoted_returns: set[tuple[str, str]],
) -> None:
    changed = True
    while changed:
        changed = False
        for key, entry in callables.items():
            if entry.exempt:
                continue
            if _propagate_entry_edges(
                key,
                entry,
                callables,
                class_bases,
                proj_bases,
                proj_indices,
                proj_names,
                proj_returns,
                promoted,
                promoted_returns,
            ):
                changed = True
        for parent_key, child_key in override_edges:
            if _sync_override_pair(
                callables[parent_key],
                callables[child_key],
                promoted,
                promoted_returns,
            ):
                changed = True


def _propagate_entry_edges(
    key: tuple[str, str],
    entry: _CallableEntry,
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
    proj_indices: dict[tuple[str, str], set[int]],
    proj_names: dict[tuple[str, str], set[str]],
    proj_returns: set[tuple[str, str]],
    promoted: dict[tuple[str, str], set[str]],
    promoted_returns: set[tuple[str, str]],
) -> bool:
    changed = False
    own_promoted = promoted[key]
    for param_name, callee_expr, pos_or_kw in entry.facts.call_edges:
        if param_name in own_promoted:
            continue
        for target in _resolve_call_targets(
            entry, callee_expr, callables, class_bases, proj_bases
        ):
            if _target_param_promoted(
                target, pos_or_kw, callables, promoted, proj_indices, proj_names
            ):
                own_promoted.add(param_name)
                changed = True
                break
    if entry.facts.has_list_return and key not in promoted_returns:
        for callee_expr in entry.facts.return_calls:
            if any(
                target in promoted_returns or target in proj_returns
                for target in _resolve_call_targets(
                    entry, callee_expr, callables, class_bases, proj_bases
                )
            ):
                promoted_returns.add(key)
                changed = True
                break
    return changed


def _target_param_promoted(
    target: tuple[str, str],
    pos_or_kw: int | str,
    callables: dict[tuple[str, str], _CallableEntry],
    promoted: dict[tuple[str, str], set[str]],
    proj_indices: dict[tuple[str, str], set[int]],
    proj_names: dict[tuple[str, str], set[str]],
) -> bool:
    if target in callables:
        target_entry = callables[target]
        target_promoted = promoted.get(target, set())
        if isinstance(pos_or_kw, str):
            return pos_or_kw in target_promoted
        if 0 <= pos_or_kw < len(target_entry.facts.param_names):
            return target_entry.facts.param_names[pos_or_kw] in target_promoted
        return False
    if isinstance(pos_or_kw, str):
        return pos_or_kw in proj_names.get(target, set())
    return pos_or_kw in proj_indices.get(target, set())


def _sync_override_pair(
    parent: _CallableEntry,
    child: _CallableEntry,
    promoted: dict[tuple[str, str], set[str]],
    promoted_returns: set[tuple[str, str]],
) -> bool:
    changed = False
    p_set = promoted[parent.key]
    c_set = promoted[child.key]
    count = min(len(parent.facts.param_names), len(child.facts.param_names))
    for idx in range(count):
        p_name = parent.facts.param_names[idx]
        c_name = child.facts.param_names[idx]
        if (
            p_name in p_set
            and c_name in child.facts.list_params
            and c_name not in c_set
        ):
            c_set.add(c_name)
            changed = True
        if (
            c_name in c_set
            and p_name in parent.facts.list_params
            and p_name not in p_set
        ):
            p_set.add(p_name)
            changed = True
    if parent.facts.has_list_return and child.facts.has_list_return:
        if parent.key in promoted_returns and child.key not in promoted_returns:
            promoted_returns.add(child.key)
            changed = True
        elif child.key in promoted_returns and parent.key not in promoted_returns:
            promoted_returns.add(parent.key)
            changed = True
    return changed


_AliasKey = tuple[str, str]


def _attr_links_from_graph(
    graph: dict[_AliasKey, set[_AliasKey]],
) -> list[tuple[str, str]]:
    """Return pairs of attribute names connected in ``graph``."""
    visited: set[_AliasKey] = set()
    links: list[tuple[str, str]] = []
    for key in graph:
        if key in visited:
            continue
        comp = _connected_nodes(graph, key)
        visited.update(comp)
        attrs = sorted(ident for tag, ident in comp if tag == "attr")
        if len(attrs) < 2:
            continue
        first = attrs[0]
        links.extend((first, other) for other in attrs[1:])
    return links


def _connected_nodes(adj: dict[_T, set[_T]], start: _T) -> set[_T]:
    seen: set[_T] = {start}
    stack: list[_T] = [start]
    while stack:
        current = stack.pop()
        for neighbor in adj.get(current, ()):
            if neighbor in seen:
                continue
            seen.add(neighbor)
            stack.append(neighbor)
    return seen


def _expr_alias_keys(expr: ast.expr) -> list[_AliasKey]:
    """Return ``("name", id)`` / ``("attr", attr)`` keys referenced by ``expr``."""
    if isinstance(expr, ast.Name):
        return [("name", expr.id)]
    if isinstance(expr, ast.Attribute):
        return [("attr", expr.attr)]
    if isinstance(expr, ast.NamedExpr):
        return [("name", expr.target.id), *_expr_alias_keys(expr.value)]
    return []


def _link_keys(graph: dict[_AliasKey, set[_AliasKey]], keys: list[_AliasKey]) -> None:
    if len(keys) < 2:
        return
    first = keys[0]
    for other in keys[1:]:
        if other == first:
            continue
        graph.setdefault(first, set()).add(other)
        graph.setdefault(other, set()).add(first)


def _scope_alias_graph(nodes: list[ast.AST]) -> dict[_AliasKey, set[_AliasKey]]:
    """Build an undirected alias graph between locals and attributes in one scope."""
    graph: dict[_AliasKey, set[_AliasKey]] = {}
    for node in nodes:
        if isinstance(node, ast.Assign):
            keys: list[_AliasKey] = []
            for target in node.targets:
                keys.extend(_expr_alias_keys(target))
            keys.extend(_expr_alias_keys(node.value))
            _link_keys(graph, keys)
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            keys = _expr_alias_keys(node.target) + _expr_alias_keys(node.value)
            _link_keys(graph, keys)
        elif isinstance(node, ast.NamedExpr):
            keys = [("name", node.target.id), *_expr_alias_keys(node.value)]
            _link_keys(graph, keys)
    return graph


def _mark_grown(node: ast.ClassDef, grown: set[str]) -> None:
    """Write ``$grown[T]`` for ``list[T]`` on each field in ``grown``."""
    for item in node.body:
        if not isinstance(item, ast.AnnAssign) or not isinstance(item.target, ast.Name):
            continue
        held = item.annotation
        empty = item.value is not None and _is_empty_container(item.value)
        if not isinstance(held, ast.Subscript) or Py2APK.compiler_j.ast_util._text(held.value) != "list":
            continue
        if empty or item.target.id in grown:
            item.annotation = Py2APK.compiler_j.ast_util._subscript(GROWN_LIST, [held.slice], held)


def _iter_scope_nodes(root: ast.AST) -> Iterator[ast.AST]:
    """Yield AST nodes in ``root`` without entering nested defs or classes."""
    stack: list[ast.AST] = list(reversed(list(ast.iter_child_nodes(root))))
    while stack:
        node = stack.pop()
        if isinstance(node, _Function | ast.ClassDef):
            continue
        yield node
        stack.extend(reversed(list(ast.iter_child_nodes(node))))


def _record_grown(
    place: ast.expr,
    graph: dict[_AliasKey, set[_AliasKey]],
    found: set[str],
) -> None:
    start: _AliasKey | None = None
    if isinstance(place, ast.Attribute):
        found.add(place.attr)
        start = ("attr", place.attr)
    elif isinstance(place, ast.Name):
        start = ("name", place.id)
    if start is None or start not in graph:
        return
    for tag, ident in _connected_nodes(graph, start):
        if tag == "attr":
            found.add(ident)


def _mark_param_linked_attrs(
    graph: dict[_AliasKey, set[_AliasKey]],
    list_params: set[str],
    found: set[str],
) -> None:
    for param in list_params:
        start: _AliasKey = ("name", param)
        if start not in graph:
            continue
        for tag, ident in _connected_nodes(graph, start):
            if tag == "attr":
                found.add(ident)


def _scan_grown_assign(
    item: ast.Assign | ast.AnnAssign,
    graph: dict[_AliasKey, set[_AliasKey]],
    found: set[str],
) -> None:
    if isinstance(item, ast.Assign):
        for target in item.targets:
            if isinstance(target, ast.Subscript) and isinstance(
                target.slice, ast.Slice
            ):
                _record_grown(target.value, graph, found)
    if item.value is None or not _is_empty_container(item.value):
        return
    targets = item.targets if isinstance(item, ast.Assign) else [item.target]
    for target in targets:
        if isinstance(target, ast.Attribute):
            _record_grown(target, graph, found)


def _scan_grown_item(
    item: ast.AST,
    graph: dict[_AliasKey, set[_AliasKey]],
    found: set[str],
) -> None:
    if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute):
        if item.func.attr in _GROW_CALLS:
            _record_grown(item.func.value, graph, found)
        return
    if isinstance(item, ast.AugAssign):
        _record_grown(item.target, graph, found)
        return
    if isinstance(item, ast.Delete):
        for target in item.targets:
            if isinstance(target, ast.Subscript):
                _record_grown(target.value, graph, found)
        return
    if isinstance(item, ast.Assign | ast.AnnAssign):
        _scan_grown_assign(item, graph, found)


def _scan_grown_scope(
    nodes: list[ast.AST],
    found: set[str],
    attr_links: list[tuple[str, str]],
    list_params: set[str] | None = None,
) -> None:
    """Record grown attribute names and field links from one scope."""
    graph = _scope_alias_graph(nodes)
    attr_links.extend(_attr_links_from_graph(graph))
    if list_params:
        _mark_param_linked_attrs(graph, list_params, found)
    for item in nodes:
        _scan_grown_item(item, graph, found)


def _scope_list_params(scope: ast.AST) -> set[str]:
    if not isinstance(scope, _Function):
        return set()
    args = scope.args.posonlyargs + scope.args.args + scope.args.kwonlyargs
    return {
        arg.arg
        for arg in args
        if _is_list_annotation(arg.annotation)
    }


def _grown_fields(tree: ast.Module) -> set[str]:
    """Return the attribute names that the module uses as a growing list."""
    found: set[str] = set()
    attr_links: list[tuple[str, str]] = []
    scopes: list[ast.AST] = [tree]
    scopes.extend(
        node for node in ast.walk(tree) if isinstance(node, _Function | ast.ClassDef)
    )
    for scope in scopes:
        _scan_grown_scope(
            list(_iter_scope_nodes(scope)),
            found,
            attr_links,
            _scope_list_params(scope),
        )
    changed = True
    while changed:
        changed = False
        for left, right in attr_links:
            if left in found and right not in found:
                found.add(right)
                changed = True
            elif right in found and left not in found:
                found.add(left)
                changed = True
    return found


def _callee_label(func: ast.expr) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return Py2APK.compiler_j.ast_util._text(func)
    return ""


def function_list_param_facts(
    node: _Function, *, has_self: bool = False
) -> tuple[frozenset[str], tuple[tuple[str, str, int | str], ...], bool]:
    """Return ``(direct_promoted, call_forwards, returns_param)`` for ``node``."""
    facts = _analyze_function_lists(node, has_self=has_self)
    forwards = tuple(
        sorted(
            (param, _callee_label(func), pos)
            for param, func, pos in facts.call_edges
            if _callee_label(func)
        )
    )
    return frozenset(facts.direct_promoted), forwards, facts.returns_param


def has_promoted_list_return(node: _Function) -> bool:
    """Return whether ``node``'s ``list[T]`` return is promoted to ``$grown[T]``."""
    return bool(getattr(node, _PROMOTED_LIST_RETURN_ATTR, False))


def promoted_list_params_of(node: _Function) -> frozenset[str]:
    """Return the promoted ``list[T]`` parameter names attached to ``node``."""
    return getattr(node, _PROMOTED_LIST_PARAMS_ATTR, frozenset())


def promote_list_annotation(annotation: ast.expr) -> ast.expr:
    """Return ``$grown[T]`` when ``annotation`` is ``list[T]``, else unchanged."""
    if (
        isinstance(annotation, ast.Subscript)
        and isinstance(annotation.value, ast.Name)
        and annotation.value.id == "list"
    ):
        return Py2APK.compiler_j.ast_util._subscript(GROWN_LIST, [annotation.slice], annotation)
    return annotation


@dataclass(frozen=True)
class PromotedListParams:
    """Computed ``$grown[T]`` promotion results for functions and methods."""

    params: dict[tuple[str, str], frozenset[str]] = field(default_factory=dict)
    returns: frozenset[tuple[str, str]] = frozenset()
    grown_fields: dict[str, frozenset[str]] = field(default_factory=dict)
