"""Pass-2 processors for generator values, nested functions, closures, and globals."""

from __future__ import annotations

import ast
import copy
from typing import TYPE_CHECKING

from Py2APK.compiler_j.generic import GROWN_LIST
from Py2APK.compiler_j.infer import (
    _Known,
    build_known,
    expr_type_of,
    iter_elem_type_of,
    local_types_of,
)

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes import Ctx

_FUSED_GENEXPR_FUNCS = frozenset({"sorted", "sum", "any", "all", "min", "max"})
_FUSED_GENEXPR_CONTAINERS = frozenset({"list", "tuple", "set", "reversed"})
_FUSED_GENEXPR_METHODS = frozenset({"join", "extend"})


def _normalize_param_type(kind: ast.expr) -> ast.expr:
    """Convert internal ``$grown[T]`` annotations to ``list[T]`` for parameters."""
    if (
        isinstance(kind, ast.Subscript)
        and isinstance(kind.value, ast.Name)
        and kind.value.id == GROWN_LIST
    ):
        return ast.Subscript(
            ast.Name("list", ast.Load()),
            copy.deepcopy(kind.slice),
            ast.Load(),
        )
    return copy.deepcopy(kind)


def _extract_iterator_elem(ann: ast.expr | None) -> ast.expr | None:
    """Return ``T`` from ``Iterator[T]`` or ``Iterable[T]``."""
    if (
        isinstance(ann, ast.Subscript)
        and isinstance(ann.value, ast.Name)
        and ann.value.id in {"Iterator", "Iterable"}
    ):
        return ann.slice
    return None


def _target_iterator_elem(ctx: Ctx) -> ast.expr | None:
    """Return element type ``T`` if the parent annotates an ``Iterator[T]`` target."""
    parent = ctx.parent
    if parent is None:
        return None
    owner, field_name = parent
    if isinstance(owner, ast.AnnAssign) and field_name == "value":
        return _extract_iterator_elem(owner.annotation)
    if isinstance(owner, ast.Return) and field_name == "value":
        fn = ctx.enclosing_function
        if fn is not None:
            return _extract_iterator_elem(fn.returns)
    return None


def _enclosing_context(ctx: Ctx) -> tuple[_Known, dict[str, ast.expr]]:
    """Build ``_Known`` and local type map for the current enclosing scopes."""
    known = (
        build_known(ctx.module, ctx.enclosing_class)
        if ctx.module is not None
        else _Known()
    )
    local: dict[str, ast.expr] = {}
    for fn in ctx.func_stack:
        local = local_types_of(fn, known, local)
    return known, local


def _iter_param_type(
    expr: ast.expr,
    known: _Known,
    local: dict[str, ast.expr],
    ctx: Ctx,
) -> ast.expr | None:
    """Infer a valid parameter type annotation for an iterable expression."""
    if (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Name)
        and expr.func.id == "range"
    ):
        ctx.ensure_import("collections.abc", "Iterator")
        return ast.Subscript(
            ast.Name("Iterator", ast.Load()),
            ast.Name("int", ast.Load()),
            ast.Load(),
        )
    found = expr_type_of(expr, known, local)
    return None if found is None else _normalize_param_type(found)


def _store_names_in(target: ast.expr) -> set[str]:
    return {
        node.id
        for node in ast.walk(target)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }


def _collect_loaded_names(node: ast.AST, bound: set[str], out: list[str]) -> None:
    """Collect loaded names in source order that are not in ``bound``."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
        if node.id not in bound and node.id not in out:
            out.append(node.id)
        return
    if isinstance(node, ast.Lambda):
        params = {arg.arg for arg in node.args.posonlyargs + node.args.args}
        _collect_loaded_names(node.body, bound | params, out)
        return
    if isinstance(node, ast.ListComp | ast.SetComp | ast.GeneratorExp):
        inner_bound = set(bound)
        for gen in node.generators:
            _collect_loaded_names(gen.iter, inner_bound, out)
            inner_bound |= _store_names_in(gen.target)
            for test in gen.ifs:
                _collect_loaded_names(test, inner_bound, out)
        _collect_loaded_names(node.elt, inner_bound, out)
        return
    if isinstance(node, ast.DictComp):
        inner_bound = set(bound)
        for gen in node.generators:
            _collect_loaded_names(gen.iter, inner_bound, out)
            inner_bound |= _store_names_in(gen.target)
            for test in gen.ifs:
                _collect_loaded_names(test, inner_bound, out)
        _collect_loaded_names(node.key, inner_bound, out)
        _collect_loaded_names(node.value, inner_bound, out)
        return
    for child in ast.iter_child_nodes(node):
        _collect_loaded_names(child, bound, out)


def _rename_names(tree: ast.AST, mapping: dict[str, str]) -> None:
    """Rename matching ``ast.Name`` nodes in place."""
    if not mapping:
        return
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in mapping:
            node.id = mapping[node.id]


def _is_fused_genexpr(node: ast.GeneratorExp, ctx: Ctx) -> bool:
    """Return True when ``node`` is directly consumed by a fused builtin or method."""
    parent = ctx.parent
    if parent is None:
        return False
    owner, field_name = parent
    if isinstance(owner, ast.Starred) and field_name == "value" and len(ctx.parents) >= 2:
        gp, gp_field = ctx.parents[-2]
        if (
            isinstance(gp, ast.Call)
            and gp_field == "args"
            and ast.unparse(gp.func) in {"asyncio.gather", "gather"}
        ):
            return True
    if not isinstance(owner, ast.Call) or field_name != "args":
        return False
    if not owner.args or owner.args[0] is not node:
        return False
    func = owner.func
    if isinstance(func, ast.Name):
        if func.id in _FUSED_GENEXPR_FUNCS:
            return True
        if (
            func.id in _FUSED_GENEXPR_CONTAINERS
            and len(owner.args) == 1
            and not owner.keywords
        ):
            return True
        if (
            func.id == "dict"
            and len(owner.args) == 1
            and not owner.keywords
            and isinstance(node.elt, ast.Tuple)
            and len(node.elt.elts) == 2
        ):
            return True
    return isinstance(func, ast.Attribute) and func.attr in _FUSED_GENEXPR_METHODS


def is_genexpr_value(node: ast.AST, ctx: Ctx) -> bool:
    """Match a generator expression in value position (not a fused consumer)."""
    return isinstance(node, ast.GeneratorExp) and not _is_fused_genexpr(node, ctx)


def lower_genexpr_value(node: ast.AST, ctx: Ctx) -> ast.AST:
    """Hoist a value-position ``GeneratorExp`` to a top-level generator function."""
    if not isinstance(node, ast.GeneratorExp):
        return node
    known, local = _enclosing_context(ctx)
    gen0 = node.generators[0]
    iter_expr = gen0.iter
    iter_type = _iter_param_type(iter_expr, known, local, ctx)
    if iter_type is None:
        ctx.error(
            node,
            "cannot infer iterable type for generator expression; "
            "annotate the iterable",
        )

    bound = _store_names_in(gen0.target)
    free_loads: list[str] = []
    for test in gen0.ifs:
        _collect_loaded_names(test, bound, free_loads)
    for gen in node.generators[1:]:
        _collect_loaded_names(gen.iter, bound, free_loads)
        bound |= _store_names_in(gen.target)
        for test in gen.ifs:
            _collect_loaded_names(test, bound, free_loads)
    _collect_loaded_names(node.elt, bound, free_loads)

    captures: list[tuple[str, str, ast.expr]] = []
    renames: dict[str, str] = {}
    for name in free_loads:
        if name not in local:
            continue
        param_name = ctx.new_name("self") if name == "self" else name
        if param_name != name:
            renames[name] = param_name
        captures.append((name, param_name, _normalize_param_type(local[name])))

    inferred = expr_type_of(node, known, local)
    elem_type = _extract_iterator_elem(inferred) or _target_iterator_elem(ctx)
    if elem_type is None:
        ctx.error(
            node,
            "cannot infer generator element type; add an annotation like "
            "g: Iterator[T] = (...) with 'from collections.abc import Iterator'",
        )

    ctx.ensure_import("collections.abc", "Iterator")
    fn_name = ctx.new_name("gen")
    it_name = ctx.new_name("it")
    params = [
        ast.arg(arg=it_name, annotation=iter_type),
        *(ast.arg(arg=pname, annotation=ptype) for _, pname, ptype in captures),
    ]
    body: list[ast.stmt] = [ast.Expr(ast.Yield(copy.deepcopy(node.elt)))]
    for idx in range(len(node.generators) - 1, -1, -1):
        gen = node.generators[idx]
        for test in reversed(gen.ifs):
            body = [ast.If(copy.deepcopy(test), body, [])]
        loop_iter: ast.expr = (
            ast.Name(it_name, ast.Load()) if idx == 0 else copy.deepcopy(gen.iter)
        )
        body = [ast.For(copy.deepcopy(gen.target), loop_iter, body, [])]
    for stmt in body:
        _rename_names(stmt, renames)

    ret_ann = ast.Subscript(
        ast.Name("Iterator", ast.Load()),
        copy.deepcopy(elem_type),
        ast.Load(),
    )
    fn_def = ast.FunctionDef(
        name=fn_name,
        args=ast.arguments([], params, None, [], [], None, []),
        body=body,
        decorator_list=[],
        returns=ret_ann,
    )
    ast.fix_missing_locations(ast.copy_location(fn_def, node))
    ctx.add_top_level(fn_def)

    call_args: list[ast.expr] = [
        iter_expr,
        *(ast.Name(orig, ast.Load()) for orig, _, _ in captures),
    ]
    return ast.Call(ast.Name(fn_name, ast.Load()), call_args, [])


def is_enumerate_value(node: ast.AST, ctx: Ctx) -> bool:
    """Match ``enumerate(...)`` used as a value (not fused in ``for`` or comp)."""
    if (
        not isinstance(node, ast.Call)
        or not isinstance(node.func, ast.Name)
        or node.func.id != "enumerate"
    ):
        return False
    parent = ctx.parent
    if parent is None:
        return True
    owner, field_name = parent
    return not (
        isinstance(owner, (ast.For, ast.AsyncFor, ast.comprehension))
        and field_name == "iter"
    )


def _enumerate_args(node: ast.Call, ctx: Ctx) -> tuple[ast.expr, ast.expr]:
    """Extract ``(iterable, start)`` from an ``enumerate`` call."""
    if not node.args or len(node.args) > 2:
        ctx.error(node, "enumerate() expects an iterable and an optional start")
    iterable = node.args[0]
    if len(node.args) == 2:
        if node.keywords:
            ctx.error(node, "enumerate() received duplicate start argument")
        return iterable, node.args[1]
    if not node.keywords:
        return iterable, ast.Constant(0)
    if len(node.keywords) != 1 or node.keywords[0].arg != "start":
        ctx.error(node, "enumerate() only accepts the 'start' keyword argument")
    return iterable, node.keywords[0].value


def lower_enumerate_value(node: ast.AST, ctx: Ctx) -> ast.AST:
    """Hoist value-position ``enumerate(items, start)`` to a top-level generator."""
    if not isinstance(node, ast.Call):
        return node
    iterable, start_expr = _enumerate_args(node, ctx)
    known, local = _enclosing_context(ctx)
    iter_type = _iter_param_type(iterable, known, local, ctx)
    elem_type = iter_elem_type_of(iterable, known, local)
    if elem_type is None:
        target_elem = _target_iterator_elem(ctx)
        if (
            isinstance(target_elem, ast.Subscript)
            and isinstance(target_elem.value, ast.Name)
            and target_elem.value.id == "tuple"
            and isinstance(target_elem.slice, ast.Tuple)
            and len(target_elem.slice.elts) == 2
        ):
            elem_type = target_elem.slice.elts[1]
    if iter_type is None or elem_type is None:
        ctx.error(
            node,
            "cannot infer enumerate() element type; annotate the iterable or "
            "target as Iterator[tuple[int, T]]",
        )

    ctx.ensure_import("collections.abc", "Iterator")
    fn_name = ctx.new_name("enum")
    it_name = ctx.new_name("it")
    start_name = ctx.new_name("start")
    idx_name = ctx.new_name("idx")
    item_name = ctx.new_name("item")

    params = [
        ast.arg(arg=it_name, annotation=iter_type),
        ast.arg(arg=start_name, annotation=ast.Name("int", ast.Load())),
    ]
    body: list[ast.stmt] = [
        ast.AnnAssign(
            target=ast.Name(idx_name, ast.Store()),
            annotation=ast.Name("int", ast.Load()),
            value=ast.Name(start_name, ast.Load()),
            simple=1,
        ),
        ast.For(
            target=ast.Name(item_name, ast.Store()),
            iter=ast.Name(it_name, ast.Load()),
            body=[
                ast.Expr(
                    ast.Yield(
                        ast.Tuple(
                            [
                                ast.Name(idx_name, ast.Load()),
                                ast.Name(item_name, ast.Load()),
                            ],
                            ast.Load(),
                        )
                    )
                ),
                ast.Assign(
                    targets=[ast.Name(idx_name, ast.Store())],
                    value=ast.BinOp(
                        ast.Name(idx_name, ast.Load()),
                        ast.Add(),
                        ast.Constant(1),
                    ),
                ),
            ],
            orelse=[],
        ),
    ]
    ret_ann = ast.Subscript(
        ast.Name("Iterator", ast.Load()),
        ast.Subscript(
            ast.Name("tuple", ast.Load()),
            ast.Tuple(
                [ast.Name("int", ast.Load()), copy.deepcopy(elem_type)],
                ast.Load(),
            ),
            ast.Load(),
        ),
        ast.Load(),
    )
    fn_def = ast.FunctionDef(
        name=fn_name,
        args=ast.arguments([], params, None, [], [], None, []),
        body=body,
        decorator_list=[],
        returns=ret_ann,
    )
    ast.fix_missing_locations(ast.copy_location(fn_def, node))
    ctx.add_top_level(fn_def)
    return ast.Call(ast.Name(fn_name, ast.Load()), [iterable, start_expr], [])
