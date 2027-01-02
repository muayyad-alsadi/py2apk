"""Pass-2 processors for generator values, nested functions, closures, and globals."""

from __future__ import annotations

import ast
import copy
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from Py2APK.compiler_j.generic import GROWN_LIST
from Py2APK.compiler_j.infer import (
    _Known,
    build_known,
    expr_type_of,
    infer_function_return,
    iter_elem_type_of,
    local_types_of,
)
from Py2APK.compiler_j.list_changes import changed_names
from Py2APK.compiler_j.passes.facts import is_eager_call
from Py2APK.compiler_j.passes.scope import is_builtin_call, is_builtin_shadowed
from Py2APK.compiler_j.scopes import (
    Comprehension,
    arg_names,
    comprehension_parts,
    function_names,
    has_own_yield,
    own_nodes,
    store_names,
)

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes.registry import Ctx

_FUSED_GENEXPR_FUNCS = frozenset({"sorted", "sum", "any", "all", "min", "max"})
_FUSED_GENEXPR_CONTAINERS = frozenset({"list", "tuple", "set", "reversed"})
_FUSED_GENEXPR_METHODS = frozenset({"join", "extend"})


def _normalize_param_type(kind: ast.expr) -> ast.expr:
    """Return a copy of *kind*, preserving ``$grown[T]`` parameter annotations."""
    return copy.deepcopy(kind)


def _is_plain_list_annotation(kind: ast.expr | None) -> bool:
    return (
        isinstance(kind, ast.Subscript)
        and isinstance(kind.value, ast.Name)
        and kind.value.id == "list"
    )


def _has_plain_list_param(node: _FnNode) -> bool:
    return any(
        _is_plain_list_annotation(arg.annotation)
        for arg in node.args.posonlyargs + node.args.args
    )


def _callable_param_type(kind: ast.expr) -> ast.expr:
    """Standardize ``Callable`` list parameters on ``$grown[T]`` (``ArrayList``)."""
    if _is_plain_list_annotation(kind) and isinstance(kind, ast.Subscript):
        return ast.Subscript(
            ast.Name(GROWN_LIST, ast.Load()),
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
    if is_builtin_call(expr, ctx, "range"):
        ctx.ensure_import("collections.abc", "Iterator")
        return ast.Subscript(
            ast.Name("Iterator", ast.Load()),
            ast.Name("int", ast.Load()),
            ast.Load(),
        )
    found = expr_type_of(expr, known, local)
    return None if found is None else _normalize_param_type(found)


def _collect_loaded_names(node: ast.AST, bound: set[str], out: list[str]) -> None:
    """Collect loaded names in source order that are not in ``bound``."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
        if node.id not in bound and node.id not in out:
            out.append(node.id)
        return
    if isinstance(node, ast.Lambda):
        _collect_loaded_names(node.body, bound.union(arg_names(node.args)), out)
        return
    if isinstance(node, Comprehension):
        inner_bound = set(bound)
        for gen in node.generators:
            _collect_loaded_names(gen.iter, inner_bound, out)
            inner_bound.update(store_names(gen.target))
            for test in gen.ifs:
                _collect_loaded_names(test, inner_bound, out)
        for part in comprehension_parts(node):
            _collect_loaded_names(part, inner_bound, out)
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
    if (
        isinstance(owner, ast.AugAssign)
        and field_name == "value"
        and isinstance(owner.op, ast.BitOr)
        and isinstance(node.elt, ast.Tuple)
        and len(node.elt.elts) == 2
    ):
        return True
    if not isinstance(owner, ast.Call) or field_name != "args":
        return False
    if not owner.args or owner.args[0] is not node:
        return False
    func = owner.func
    if isinstance(func, ast.Name) and is_builtin_shadowed(func.id, ctx):
        return False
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
    if not isinstance(func, ast.Attribute):
        return False
    if func.attr == "update":
        known, local = _enclosing_context(ctx)
        return is_type_of(expr_type_of(func.value, known, local), "dict")
    return func.attr in _FUSED_GENEXPR_METHODS


def is_type_of(kind: ast.expr | None, *names: str) -> bool:
    """Return whether the annotation ``kind`` is one of ``names``, or ``name[T]``."""
    named = kind.value if isinstance(kind, ast.Subscript) else kind
    return isinstance(named, ast.Name) and named.id in names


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

    bound = set(store_names(gen0.target))
    free_loads: list[str] = []
    for test in gen0.ifs:
        _collect_loaded_names(test, bound, free_loads)
    for gen in node.generators[1:]:
        _collect_loaded_names(gen.iter, bound, free_loads)
        bound.update(store_names(gen.target))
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
    if not is_builtin_call(node, ctx, "enumerate"):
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


_FnNode = ast.FunctionDef | ast.AsyncFunctionDef


def _fn_node(scope: _Scope) -> _FnNode:
    if not isinstance(scope.node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        msg = f"expected function scope, got {type(scope.node).__name__}"
        raise TypeError(msg)
    return scope.node


class _Scope:
    """Scope metadata for one function or lambda inside a closure root."""

    def __init__(self, node: _FnNode | ast.Lambda, parent: _Scope | None) -> None:
        self.node = node
        self.parent = parent
        self.depth = 0 if parent is None else parent.depth + 1
        self.children: list[_Scope] = []
        names = function_names(node)
        self.params: list[str] = arg_names(node.args)
        self.nonlocals = names.nonlocals
        self.globals_ = names.globals
        self.locals = names.locals
        self.imported = names.imported
        """An import is a local name, but it has no value that can be captured."""
        self.assigned_count: dict[str, int] = {}
        self.assigned_in_loop: set[str] = set()
        self.assigned_after_def: set[str] = set()
        body = [node.body] if isinstance(node, ast.Lambda) else node.body
        self.list_mutated: set[str] = {
            name
            for item in own_nodes(body)
            for name in changed_names(item, items=True)
        }
        self.reads: set[str] = set()
        self.writes: set[str] = set()
        self.nested_defs: dict[str, _Scope] = {}
        self.hoisted_name: str = ""


def _has_closure_construct(node: _FnNode) -> bool:
    """Return True if ``node`` contains a nested def, class, or lambda."""
    return any(
        isinstance(item, _FnNode | ast.ClassDef | ast.Lambda)
        for item in own_nodes(node.body)
    )


def _collect_direct_calls(
    fn_body: list[ast.stmt], fname: str
) -> tuple[list[ast.Call], set[int]] | None:
    calls: list[ast.Call] = []
    call_func_ids: set[int] = set()
    for stmt in fn_body:
        for child in ast.walk(stmt):
            if not (
                isinstance(child, ast.Call)
                and isinstance(child.func, ast.Name)
                and child.func.id == fname
            ):
                continue
            if child.keywords or any(isinstance(a, ast.Starred) for a in child.args):
                return None
            calls.append(child)
            call_func_ids.add(id(child.func))
    return (calls, call_func_ids) if calls else None


def _is_direct_call_only(fn_body: list[ast.stmt], fname: str) -> list[ast.Call] | None:
    """Return all calls to ``fname`` if it is only assigned once and only called."""
    found = _collect_direct_calls(fn_body, fname)
    if found is None:
        return None
    calls, call_func_ids = found
    assigns = 0
    for stmt in fn_body:
        for child in ast.walk(stmt):
            if not isinstance(child, ast.Name) or child.id != fname:
                continue
            if isinstance(child.ctx, ast.Store):
                assigns += 1
            elif isinstance(child.ctx, ast.Load) and id(child) not in call_func_ids:
                return None
    return calls if assigns == 1 else None


def _infer_lambda_param_types(
    lam: ast.Lambda,
    calls: list[ast.Call],
    known: _Known,
    local: dict[str, ast.expr],
) -> list[ast.expr] | None:
    pos_args = list(lam.args.posonlyargs) + list(lam.args.args)
    defaults = lam.args.defaults
    min_pos = len(pos_args) - len(defaults)
    types: list[ast.expr | None] = [None] * len(pos_args)
    for idx, d in enumerate(defaults, start=min_pos):
        types[idx] = expr_type_of(d, known, local)
    for call in calls:
        if not (min_pos <= len(call.args) <= len(pos_args)):
            return None
        for idx, arg in enumerate(call.args):
            if types[idx] is None:
                types[idx] = expr_type_of(arg, known, local)
    if any(t is None for t in types):
        return None
    return [copy.deepcopy(t) for t in types if t is not None]


def _fill_omitted_calls(
    calls: list[ast.Call], min_pos: int, saved_names: list[str]
) -> None:
    for call in calls:
        for idx in range(len(call.args), min_pos + len(saved_names)):
            call.args.append(
                ast.copy_location(
                    ast.Name(saved_names[idx - min_pos], ast.Load()), call
                )
            )


def _rewrite_local_defaulted_lambda(
    stmt: ast.Assign,
    fn_body: list[ast.stmt],
    known: _Known,
    local: dict[str, ast.expr],
    ctx: Ctx,
) -> list[ast.stmt] | None:
    if (
        len(stmt.targets) != 1
        or not isinstance(stmt.targets[0], ast.Name)
        or not isinstance(stmt.value, ast.Lambda)
    ):
        return None
    lam = stmt.value
    if (
        not lam.args.defaults
        or lam.args.vararg is not None
        or lam.args.kwarg is not None
        or lam.args.kwonlyargs
    ):
        return None
    fname = stmt.targets[0].id
    calls = _is_direct_call_only(fn_body, fname)
    if calls is None:
        return None
    param_types = _infer_lambda_param_types(lam, calls, known, local)
    if param_types is None:
        return None
    pos_args = list(lam.args.posonlyargs) + list(lam.args.args)
    min_pos = len(pos_args) - len(lam.args.defaults)
    inner_local = dict(local)
    for p, t in zip(pos_args, param_types, strict=True):
        inner_local[p.arg] = t
    ret_type = expr_type_of(lam.body, known, inner_local)
    if ret_type is None:
        return None
    return _build_local_lambda_def(
        fname, pos_args, param_types, ret_type, lam, calls, min_pos, stmt, ctx
    )


def _build_local_lambda_def(
    fname: str,
    pos_args: list[ast.arg],
    param_types: list[ast.expr],
    ret_type: ast.expr,
    lam: ast.Lambda,
    calls: list[ast.Call],
    min_pos: int,
    stmt: ast.Assign,
    ctx: Ctx,
) -> list[ast.stmt]:
    prefix: list[ast.stmt] = []
    fn_defaults: list[ast.expr] = []
    if all(isinstance(d, ast.Constant) for d in lam.args.defaults):
        fn_defaults = [copy.deepcopy(d) for d in lam.args.defaults]
    else:
        saved_names: list[str] = []
        for d in lam.args.defaults:
            sname = ctx.new_name("ldef")
            saved_names.append(sname)
            prefix.append(
                ast.copy_location(
                    ast.Assign([ast.Name(sname, ast.Store())], copy.deepcopy(d)),
                    stmt,
                )
            )
        _fill_omitted_calls(calls, min_pos, saved_names)
    fn_args = ast.arguments(
        [],
        [
            ast.arg(p.arg, annotation=t)
            for p, t in zip(pos_args, param_types, strict=True)
        ],
        None,
        [],
        [],
        None,
        fn_defaults,
    )
    fn_def = ast.FunctionDef(
        name=fname,
        args=fn_args,
        body=[ast.Return(copy.deepcopy(lam.body))],
        decorator_list=[],
        returns=copy.deepcopy(ret_type),
    )
    ast.fix_missing_locations(ast.copy_location(fn_def, stmt))
    return [*prefix, fn_def]


def is_local_defaulted_lambda(node: ast.AST, ctx: Ctx) -> bool:
    """Match a function body that defines a direct-call local defaulted lambda."""
    _ = ctx
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    return any(
        isinstance(s, ast.Assign)
        and len(s.targets) == 1
        and isinstance(s.targets[0], ast.Name)
        and isinstance(s.value, ast.Lambda)
        and bool(s.value.args.defaults)
        for s in node.body
    )


def lower_local_defaulted_lambda(node: ast.AST, ctx: Ctx) -> ast.AST:
    """Lower direct-call local ``f = lambda x, y=1: ...`` to a local ``def``."""
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return node
    known = build_known(ctx.module, ctx.enclosing_class) if ctx.module else _Known()
    local = local_types_of(node, known)
    new_body: list[ast.stmt] = []
    changed = False
    for stmt in node.body:
        if isinstance(stmt, ast.Assign):
            rebuilt = _rewrite_local_defaulted_lambda(stmt, node.body, known, local, ctx)
            if rebuilt is not None:
                new_body.extend(rebuilt)
                changed = True
                continue
        new_body.append(stmt)
    if changed:
        node.body = new_body
        ast.fix_missing_locations(ast.copy_location(node, node))
    return node


def is_closure_root(node: ast.AST, ctx: Ctx) -> bool:
    """Match an outermost function that contains nested defs, classes, or lambdas."""
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    if ctx.func_stack:
        return False
    return _has_closure_construct(node)


def _record_assign(
    scope: _Scope,
    name: str,
    *,
    in_loop: bool,
    seen_def: bool,
    weight: int = 1,
) -> None:
    scope.assigned_count[name] = scope.assigned_count.get(name, 0) + weight
    scope.writes.add(name)
    if in_loop:
        scope.assigned_in_loop.add(name)
    if seen_def:
        scope.assigned_after_def.add(name)


def _record_target(
    scope: _Scope,
    target: ast.expr,
    *,
    in_loop: bool,
    seen_def: bool,
) -> None:
    if isinstance(target, ast.Name):
        _record_assign(scope, target.id, in_loop=in_loop, seen_def=seen_def)
        return
    if isinstance(target, ast.Tuple | ast.List):
        for elt in target.elts:
            _record_target(scope, elt, in_loop=in_loop, seen_def=seen_def)


def _scan_lambda(
    scope: _Scope,
    expr: ast.Lambda,
    bound: set[str],
    *,
    in_loop: bool,
    seen_def: bool,
    ctx: Ctx,
) -> None:
    for default in [*expr.args.defaults, *expr.args.kw_defaults]:
        if default is not None:
            _scan_expr(
                scope, default, bound, in_loop=in_loop, seen_def=seen_def, ctx=ctx
            )
    child = _Scope(expr, scope)
    scope.children.append(child)
    _scan_expr(
        child, expr.body, set(child.params), in_loop=False, seen_def=False, ctx=ctx
    )


def _scan_expr(
    scope: _Scope,
    expr: ast.AST,
    bound: set[str],
    *,
    in_loop: bool,
    seen_def: bool,
    ctx: Ctx,
) -> None:
    if isinstance(expr, ast.Name) and isinstance(expr.ctx, ast.Load):
        if expr.id not in bound:
            scope.reads.add(expr.id)
        return
    if isinstance(expr, ast.Lambda) and is_eager_call(expr):
        # The writer reads these names now, so they are not captures.
        _scan_expr(
            scope, expr.body, bound, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )
        return
    if isinstance(expr, ast.Lambda):
        _scan_lambda(
            scope, expr, bound, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )
        return
    if isinstance(expr, ast.NamedExpr):
        _scan_expr(
            scope, expr.value, bound, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )
        _record_assign(scope, expr.target.id, in_loop=in_loop, seen_def=seen_def)
        return
    if isinstance(expr, Comprehension):
        inner = set(bound)
        for gen in expr.generators:
            _scan_expr(
                scope, gen.iter, inner, in_loop=in_loop, seen_def=seen_def, ctx=ctx
            )
            inner.update(store_names(gen.target))
            for test in gen.ifs:
                _scan_expr(
                    scope, test, inner, in_loop=in_loop, seen_def=seen_def, ctx=ctx
                )
        for part in comprehension_parts(expr):
            _scan_expr(
                scope, part, inner, in_loop=in_loop, seen_def=seen_def, ctx=ctx
            )
        return
    for child_node in ast.iter_child_nodes(expr):
        _scan_expr(
            scope, child_node, bound, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )


def _scan_compound_stmt(
    scope: _Scope,
    stmt: ast.stmt,
    *,
    in_loop: bool,
    seen_def: bool,
    ctx: Ctx,
) -> tuple[bool, bool]:
    if isinstance(stmt, (ast.For, ast.AsyncFor)):
        _scan_expr(scope, stmt.iter, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx)
        _record_target(scope, stmt.target, in_loop=True, seen_def=seen_def)
        seen_def = _scan_stmts(
            scope, stmt.body, in_loop=True, seen_def=seen_def, ctx=ctx
        )
        return True, _scan_stmts(
            scope, stmt.orelse, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )
    if isinstance(stmt, ast.While):
        _scan_expr(scope, stmt.test, set(), in_loop=True, seen_def=seen_def, ctx=ctx)
        seen_def = _scan_stmts(
            scope, stmt.body, in_loop=True, seen_def=seen_def, ctx=ctx
        )
        return True, _scan_stmts(
            scope, stmt.orelse, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )
    if isinstance(stmt, ast.If):
        _scan_expr(scope, stmt.test, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx)
        base = dict(scope.assigned_count)
        s1 = _scan_stmts(scope, stmt.body, in_loop=in_loop, seen_def=seen_def, ctx=ctx)
        after_body = dict(scope.assigned_count)
        scope.assigned_count = dict(base)
        s2 = _scan_stmts(
            scope, stmt.orelse, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )
        for name, count in after_body.items():
            scope.assigned_count[name] = max(scope.assigned_count.get(name, 0), count)
        return True, seen_def or s1 or s2
    if isinstance(stmt, (ast.With, ast.AsyncWith)):
        for item in stmt.items:
            _scan_expr(
                scope, item.context_expr, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx
            )
            if item.optional_vars is not None:
                _record_target(
                    scope, item.optional_vars, in_loop=in_loop, seen_def=seen_def
                )
        return True, _scan_stmts(
            scope, stmt.body, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )
    if isinstance(stmt, ast.Try):
        base = dict(scope.assigned_count)
        s_body = _scan_stmts(
            scope, stmt.body, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )
        s_body = _scan_stmts(
            scope, stmt.orelse, in_loop=in_loop, seen_def=s_body, ctx=ctx
        )
        merged = dict(scope.assigned_count)
        any_def = s_body
        for handler in stmt.handlers:
            scope.assigned_count = dict(base)
            if handler.type is not None:
                _scan_expr(
                    scope, handler.type, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx
                )
            if handler.name is not None:
                _record_assign(scope, handler.name, in_loop=in_loop, seen_def=seen_def)
            s_h = _scan_stmts(
                scope, handler.body, in_loop=in_loop, seen_def=seen_def, ctx=ctx
            )
            any_def = any_def or s_h
            for name, count in scope.assigned_count.items():
                merged[name] = max(merged.get(name, 0), count)
        scope.assigned_count = merged
        return True, _scan_stmts(
            scope, stmt.finalbody, in_loop=in_loop, seen_def=any_def, ctx=ctx
        )
    return False, seen_def


def _scan_nested_def(
    scope: _Scope,
    stmt: _FnNode,
    *,
    in_loop: bool,
    seen_def: bool,
    ctx: Ctx,
) -> bool:
    if stmt.decorator_list:
        ctx.error(
            stmt,
            "decorators on nested functions are not supported; "
            "move the function to module level",
        )
    for default in stmt.args.defaults:
        _scan_expr(scope, default, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx)
    for kw_default in stmt.args.kw_defaults:
        if kw_default is not None:
            _scan_expr(
                scope, kw_default, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx
            )
    child = _Scope(stmt, scope)
    scope.children.append(child)
    scope.nested_defs[stmt.name] = child
    _scan_stmts(child, stmt.body, in_loop=False, seen_def=False, ctx=ctx)
    return True


def _scan_one_stmt(
    scope: _Scope,
    stmt: ast.stmt,
    *,
    in_loop: bool,
    seen_def: bool,
    ctx: Ctx,
) -> bool:
    if isinstance(stmt, ast.ClassDef):
        ctx.error(
            stmt,
            "local classes inside functions are not supported; "
            "move the class to module level",
        )
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return _scan_nested_def(
            scope, stmt, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )
    if isinstance(stmt, ast.Nonlocal | ast.Global):
        return seen_def
    handled, next_seen = _scan_compound_stmt(
        scope, stmt, in_loop=in_loop, seen_def=seen_def, ctx=ctx
    )
    if handled:
        return next_seen
    if isinstance(stmt, ast.Assign):
        _scan_expr(scope, stmt.value, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx)
        for target in stmt.targets:
            _record_target(scope, target, in_loop=in_loop, seen_def=seen_def)
            if not isinstance(target, ast.Name):
                _scan_expr(
                    scope, target, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx
                )
        return seen_def or any(isinstance(n, ast.Lambda) for n in ast.walk(stmt.value))
    if isinstance(stmt, ast.AnnAssign):
        if stmt.value is not None:
            _scan_expr(
                scope, stmt.value, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx
            )
            _record_target(scope, stmt.target, in_loop=in_loop, seen_def=seen_def)
            return seen_def or any(
                isinstance(n, ast.Lambda) for n in ast.walk(stmt.value)
            )
        if isinstance(stmt.target, ast.Name):
            scope.assigned_count.setdefault(stmt.target.id, 0)
        return seen_def
    if isinstance(stmt, ast.AugAssign):
        _scan_expr(scope, stmt.value, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx)
        if isinstance(stmt.target, ast.Name):
            scope.reads.add(stmt.target.id)
            _record_assign(
                scope, stmt.target.id, in_loop=in_loop, seen_def=seen_def, weight=2
            )
        else:
            _scan_expr(
                scope, stmt.target, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx
            )
        return seen_def
    if isinstance(stmt, ast.Delete):
        for target in stmt.targets:
            if isinstance(target, ast.Name):
                _record_assign(
                    scope, target.id, in_loop=in_loop, seen_def=seen_def, weight=2
                )
            else:
                _scan_expr(
                    scope, target, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx
                )
        return seen_def
    _scan_expr(scope, stmt, set(), in_loop=in_loop, seen_def=seen_def, ctx=ctx)
    return seen_def or any(isinstance(n, ast.Lambda) for n in ast.walk(stmt))


def _scan_stmts(
    scope: _Scope,
    stmts: list[ast.stmt],
    *,
    in_loop: bool,
    seen_def: bool,
    ctx: Ctx,
) -> bool:
    for stmt in stmts:
        seen_def = _scan_one_stmt(
            scope, stmt, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )
    return seen_def


def _all_scopes(root: _Scope) -> list[_Scope]:
    out: list[_Scope] = []
    stack = [root]
    while stack:
        cur = stack.pop()
        out.append(cur)
        stack.extend(reversed(cur.children))
    return out


def _resolve_captures(
    scopes: list[_Scope],
) -> tuple[dict[_Scope, set[tuple[_Scope, str]]], dict[_Scope, set[_Scope]]]:
    """Compute direct and transitive captures to a fixed point."""
    var_caps: dict[_Scope, set[tuple[_Scope, str]]] = {s: set() for s in scopes}
    def_refs: dict[_Scope, set[_Scope]] = {s: set() for s in scopes}

    for scope in scopes:
        used = scope.reads | scope.writes | scope.nonlocals
        for name in used:
            if name in scope.locals or name in scope.globals_:
                continue
            anc = scope.parent
            while anc is not None:
                if name in anc.imported:
                    break
                if name in anc.nested_defs:
                    def_refs[scope].add(anc.nested_defs[name])
                    break
                if name in anc.locals:
                    var_caps[scope].add((anc, name))
                    break
                anc = anc.parent

    changed = True
    while changed:
        changed = False
        for scope in scopes:
            for child in scope.children:
                for cap in var_caps[child]:
                    if cap[0] is not scope and cap not in var_caps[scope]:
                        var_caps[scope].add(cap)
                        changed = True
                for target_def in def_refs[child]:
                    if (
                        target_def.parent is not scope
                        and target_def is not scope
                        and target_def not in def_refs[scope]
                    ):
                        def_refs[scope].add(target_def)
                        changed = True
            for target_def in list(def_refs[scope]):
                for cap in var_caps[target_def]:
                    if cap[0] is not scope and cap not in var_caps[scope]:
                        var_caps[scope].add(cap)
                        changed = True
    return var_caps, def_refs


def _is_list_type(kind: ast.expr) -> bool:
    return (
        isinstance(kind, ast.Subscript)
        and isinstance(kind.value, ast.Name)
        and kind.value.id in {"list", GROWN_LIST}
    )


def _box_field_type(kind: ast.expr) -> ast.expr:
    if (
        isinstance(kind, ast.Subscript)
        and isinstance(kind.value, ast.Name)
        and kind.value.id in {"list", GROWN_LIST}
    ):
        return ast.Subscript(
            ast.Name(GROWN_LIST, ast.Load()),
            copy.deepcopy(kind.slice),
            ast.Load(),
        )
    return copy.deepcopy(kind)


def _box_class_key(field_type: ast.expr, with_init: bool, cls_name: str | None) -> str:
    if cls_name is not None:
        return f"gn:{cls_name}"
    return f"g:{ast.unparse(field_type)}" if with_init else ast.unparse(field_type)


def _get_or_create_box_class(
    field_type: ast.expr,
    origin: ast.AST,
    ctx: Ctx,
    *,
    with_init: bool = False,
    cls_name: str | None = None,
) -> str:
    key = _box_class_key(field_type, with_init, cls_name)
    existing = ctx.box_classes.get(key)
    if existing is not None:
        return existing
    resolved = cls_name or ctx.new_name("GBox" if with_init else "Box")
    init_args = (
        [ast.arg("self"), ast.arg("v", annotation=copy.deepcopy(field_type))]
        if with_init
        else [ast.arg("self")]
    )
    init_body: list[ast.stmt] = (
        [
            ast.Assign(
                [ast.Attribute(ast.Name("self", ast.Load()), "v", ast.Store())],
                ast.Name("v", ast.Load()),
            )
        ]
        if with_init
        else [ast.Pass()]
    )
    init_fn = ast.FunctionDef(
        name="__init__",
        args=ast.arguments([], init_args, None, [], [], None, []),
        body=init_body,
        decorator_list=[],
        returns=ast.Constant(None),
    )
    cls_def = ast.ClassDef(
        name=resolved,
        bases=[],
        keywords=[],
        body=[
            ast.AnnAssign(
                target=ast.Name("v", ast.Store()),
                annotation=copy.deepcopy(field_type),
                value=None,
                simple=1,
            ),
            init_fn,
        ],
        decorator_list=[],
    )
    ast.fix_missing_locations(ast.copy_location(cls_def, origin))
    ctx.add_top_level(cls_def)
    ctx.box_classes[key] = resolved
    return resolved


def _infer_yield_return(
    node: _FnNode, known: _Known, local: dict[str, ast.expr], ctx: Ctx
) -> ast.expr | None:
    elem: ast.expr | None = None
    for item in own_nodes(node.body):
        if elem is None and isinstance(item, ast.Yield) and item.value is not None:
            elem = expr_type_of(item.value, known, local)
    if elem is None:
        return None
    ctx.ensure_import("collections.abc", "Iterator")
    return ast.Subscript(
        ast.Name("Iterator", ast.Load()), copy.deepcopy(elem), ast.Load()
    )


def _callable_type_for(node: _FnNode, ctx: Ctx) -> ast.expr:
    ctx.ensure_import("collections.abc", "Callable")
    param_types: list[ast.expr] = []
    for arg in node.args.posonlyargs + node.args.args:
        if arg.annotation is None:
            ctx.error(
                node,
                f"nested function '{node.name}' parameter '{arg.arg}' needs a type "
                "annotation to be used as a value",
            )
        param_types.append(_callable_param_type(arg.annotation))
    ret = (
        copy.deepcopy(node.returns)
        if node.returns is not None
        else ast.Constant(None)
    )
    return ast.Subscript(
        ast.Name("Callable", ast.Load()),
        ast.Tuple([ast.List(param_types, ast.Load()), ret], ast.Load()),
        ast.Load(),
    )


def _box_attr(box_name: str, mode: ast.expr_context) -> ast.Attribute:
    return ast.Attribute(ast.Name(box_name, ast.Load()), "v", mode)


class _ScopedWalker(ABC):
    """Walk one function body and replace the names that live in a box.

    A subclass is the policy. It says which names have a box, and it handles
    the few calls and statements that differ.
    """

    def __init__(self, ctx: Ctx) -> None:
        self.ctx = ctx

    @abstractmethod
    def box_slot(self, name: str, mode: ast.expr_context) -> ast.expr | None:
        """Return the box slot of ``name``, or ``None`` when it has no box."""

    def load_name(self, node: ast.Name) -> ast.expr:
        """Return the value of a name that no inner scope binds."""
        return self.box_slot(node.id, ast.Load()) or node

    def rewrite_call(self, node: ast.Call, bound: frozenset[str]) -> ast.expr:
        """Rewrite one call. An ``ast.keyword`` is not an expression itself."""
        self._rewrite_fields(node, bound)
        for kw in node.keywords:
            kw.value = self.rewrite_expr(kw.value, bound)
        return node

    def rewrite_own_stmt(self, stmt: ast.stmt) -> list[ast.stmt] | None:
        """Return the policy's own form of ``stmt``, or ``None`` for the shared one."""
        _ = stmt
        return None

    def rewrite_expr(
        self, expr: ast.expr, bound: frozenset[str] = frozenset()
    ) -> ast.expr:
        """Rewrite ``expr``. Inner scopes bind the names in ``bound``."""
        if isinstance(expr, ast.Name):
            if expr.id in bound or not isinstance(expr.ctx, ast.Load):
                return expr
            return self.load_name(expr)
        if isinstance(expr, ast.Call):
            return self.rewrite_call(expr, bound)
        if isinstance(expr, ast.Lambda):
            expr.args.defaults = [
                self.rewrite_expr(d, bound) for d in expr.args.defaults
            ]
            expr.args.kw_defaults = [
                None if d is None else self.rewrite_expr(d, bound)
                for d in expr.args.kw_defaults
            ]
            expr.body = self.rewrite_expr(
                expr.body, bound.union(arg_names(expr.args))
            )
            return expr
        if isinstance(expr, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp):
            self._rewrite_comprehension(expr, bound)
            return expr
        self._rewrite_fields(expr, bound)
        return expr

    def rewrite_stmts(self, stmts: list[ast.stmt]) -> list[ast.stmt]:
        """Rewrite one block. An empty result becomes ``pass``."""
        out: list[ast.stmt] = []
        for stmt in stmts:
            out.extend(self._rewrite_stmt(stmt))
        return out or [ast.Pass()]

    def _rewrite_fields(
        self, node: ast.expr | ast.stmt, bound: frozenset[str] = frozenset()
    ) -> None:
        """Rewrite the direct child expressions of ``node`` in place."""
        for field_name, val in ast.iter_fields(node):
            if isinstance(val, ast.expr):
                setattr(node, field_name, self.rewrite_expr(val, bound))
            elif isinstance(val, list):
                items = [
                    self.rewrite_expr(v, bound) if isinstance(v, ast.expr) else v
                    for v in val
                ]
                setattr(node, field_name, items)

    def _rewrite_comprehension(
        self,
        expr: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
        bound: frozenset[str],
    ) -> None:
        for gen in expr.generators:
            gen.iter = self.rewrite_expr(gen.iter, bound)
            bound = bound.union(store_names(gen.target))
            gen.ifs = [self.rewrite_expr(test, bound) for test in gen.ifs]
        # Only the result fields are expressions here. The clauses are done.
        for field_name, val in ast.iter_fields(expr):
            if isinstance(val, ast.expr):
                setattr(expr, field_name, self.rewrite_expr(val, bound))

    def _rewrite_store_target(self, target: ast.expr) -> ast.expr:
        if isinstance(target, ast.Name):
            return self.box_slot(target.id, ast.Store()) or target
        if isinstance(target, ast.Subscript):
            target.value = self.rewrite_expr(target.value)
            target.slice = self.rewrite_expr(target.slice)
        elif isinstance(target, ast.Attribute):
            target.value = self.rewrite_expr(target.value)
        return target

    def _hold_target(self, target: ast.expr) -> tuple[ast.expr, list[ast.stmt]]:
        """Replace boxed names with ``$held`` names, and return the box stores."""
        stores: list[ast.stmt] = []
        return self._held(target, stores), stores

    def _held(self, node: ast.expr, stores: list[ast.stmt]) -> ast.expr:
        if isinstance(node, ast.Name):
            held = self._hold_name(node.id, stores)
            return node if held is None else ast.Name(held, ast.Store())
        if isinstance(node, ast.Tuple):
            return ast.Tuple([self._held(elt, stores) for elt in node.elts], ast.Store())
        if isinstance(node, ast.List):
            return ast.List([self._held(elt, stores) for elt in node.elts], ast.Store())
        return node

    def _hold_name(self, name: str, stores: list[ast.stmt]) -> str | None:
        """Queue ``box = $held`` for a boxed name, and return the held name."""
        slot = self.box_slot(name, ast.Store())
        if slot is None:
            return None
        held = self.ctx.new_name("held")
        stores.append(ast.Assign([slot], ast.Name(held, ast.Load())))
        return held

    def _rewrite_stmt(self, stmt: ast.stmt) -> list[ast.stmt]:
        own = self.rewrite_own_stmt(stmt)
        if own is not None:
            return own
        if isinstance(stmt, ast.Assign):
            return self._rewrite_assign(stmt)
        if isinstance(stmt, ast.AugAssign):
            return [self._rewrite_aug_assign(stmt)]
        if isinstance(stmt, (ast.For, ast.AsyncFor)):
            self._rewrite_for(stmt)
        elif isinstance(stmt, (ast.While, ast.If)):
            stmt.test = self.rewrite_expr(stmt.test)
            stmt.body = self.rewrite_stmts(stmt.body)
            stmt.orelse = self._rewrite_optional(stmt.orelse)
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            self._rewrite_with(stmt)
        elif isinstance(stmt, ast.Try):
            self._rewrite_try(stmt)
        else:
            self._rewrite_fields(stmt)
        return [stmt]

    def _rewrite_optional(self, stmts: list[ast.stmt]) -> list[ast.stmt]:
        return self.rewrite_stmts(stmts) if stmts else stmts

    def _rewrite_assign(self, stmt: ast.Assign) -> list[ast.stmt]:
        stmt.value = self.rewrite_expr(stmt.value)
        extra: list[ast.stmt] = []
        targets: list[ast.expr] = []
        for target in stmt.targets:
            if isinstance(target, ast.Tuple | ast.List):
                held, stores = self._hold_target(target)
                targets.append(held)
                extra.extend(stores)
            else:
                targets.append(self._rewrite_store_target(target))
        stmt.targets = targets
        return [stmt, *extra]

    def _rewrite_aug_assign(self, stmt: ast.AugAssign) -> ast.stmt:
        rhs = self.rewrite_expr(stmt.value)
        if isinstance(stmt.target, ast.Name):
            slot = self.box_slot(stmt.target.id, ast.Store())
            if isinstance(slot, (ast.Attribute, ast.Subscript)):
                return ast.copy_location(ast.AugAssign(slot, stmt.op, rhs), stmt)
        self._rewrite_store_target(stmt.target)
        stmt.value = rhs
        return stmt

    def _rewrite_for(self, stmt: ast.For | ast.AsyncFor) -> None:
        stmt.iter = self.rewrite_expr(stmt.iter)
        stmt.target, stores = self._hold_target(stmt.target)
        stmt.body = stores + self.rewrite_stmts(stmt.body)
        stmt.orelse = self._rewrite_optional(stmt.orelse)

    def _rewrite_with(self, stmt: ast.With | ast.AsyncWith) -> None:
        extra: list[ast.stmt] = []
        for item in stmt.items:
            item.context_expr = self.rewrite_expr(item.context_expr)
            if item.optional_vars is None:
                continue
            item.optional_vars, stores = self._hold_target(item.optional_vars)
            extra.extend(stores)
        stmt.body = extra + self.rewrite_stmts(stmt.body)

    def _rewrite_try(self, stmt: ast.Try) -> None:
        stmt.body = self.rewrite_stmts(stmt.body)
        for handler in stmt.handlers:
            stores: list[ast.stmt] = []
            if handler.name is not None:
                handler.name = self._hold_name(handler.name, stores) or handler.name
            handler.body = stores + self.rewrite_stmts(handler.body)
        stmt.orelse = self._rewrite_optional(stmt.orelse)
        stmt.finalbody = self._rewrite_optional(stmt.finalbody)


class _ClosureRewriter(_ScopedWalker):
    """Use the resolved captures of one scope: boxes, renames, and hoisted defs."""

    def __init__(
        self,
        scope: _Scope,
        *,
        boxed_names: dict[str, str],
        renames: dict[str, str],
        visible_defs: dict[str, _Scope],
        cap_order: dict[_Scope, list[tuple[_Scope, str]]],
        boxed_all: dict[tuple[_Scope, str], tuple[str, str]],
        scope_param_names: dict[_Scope, dict[tuple[_Scope, str], str]],
        ctx: Ctx,
    ) -> None:
        super().__init__(ctx)
        self.scope = scope
        self.boxed_names = boxed_names
        self.renames = renames
        self.visible_defs = visible_defs
        self.cap_order = cap_order
        self.boxed_all = boxed_all
        self.scope_param_names = scope_param_names

    def box_slot(self, name: str, mode: ast.expr_context) -> ast.expr | None:
        """Return ``$box.v`` for a boxed capture."""
        box_name = self.boxed_names.get(name)
        return None if box_name is None else _box_attr(box_name, mode)

    def _capture_arg_expr(self, owner: _Scope, var: str) -> ast.expr:
        if (owner, var) in self.boxed_all:
            box_name, _ = self.boxed_all[(owner, var)]
            return ast.Name(box_name, ast.Load())
        if owner is self.scope:
            return ast.Name(self.renames.get(var, var), ast.Load())
        local_param = self.scope_param_names[self.scope].get((owner, var), var)
        return ast.Name(local_param, ast.Load())

    def _capture_args_for(self, target_def: _Scope) -> list[ast.expr]:
        return [
            self._capture_arg_expr(owner, var)
            for owner, var in self.cap_order[target_def]
        ]

    def _def_as_value(self, node: ast.Name, target_def: _Scope) -> ast.expr:
        fn = _fn_node(target_def)
        if fn.args.vararg is not None or fn.args.kwarg is not None:
            self.ctx.error(
                node,
                f"nested function '{fn.name}' with *args or **kwargs cannot be "
                "used as a value",
            )
        has_defaults = bool(
            fn.args.defaults or any(d is not None for d in fn.args.kw_defaults)
        )
        caps = self._capture_args_for(target_def)
        if not caps and not _has_plain_list_param(fn) and not has_defaults:
            return ast.Name(target_def.hoisted_name, ast.Load())
        pos_names = [a.arg for a in fn.args.posonlyargs + fn.args.args]
        kw_names = [a.arg for a in fn.args.kwonlyargs]
        lam_args = ast.arguments(
            [],
            [ast.arg(a) for a in pos_names],
            None,
            [ast.arg(a) for a in kw_names],
            [copy.deepcopy(d) for d in fn.args.kw_defaults],
            None,
            [copy.deepcopy(d) for d in fn.args.defaults],
        )
        call = ast.Call(
            ast.Name(target_def.hoisted_name, ast.Load()),
            [*caps, *(ast.Name(a, ast.Load()) for a in pos_names)],
            [ast.keyword(a, ast.Name(a, ast.Load())) for a in kw_names],
        )
        return ast.Lambda(lam_args, call)

    def load_name(self, node: ast.Name) -> ast.expr:
        """Return a nested def as a value, a box slot, or a renamed capture."""
        if node.id in self.visible_defs:
            return self._def_as_value(node, self.visible_defs[node.id])
        slot = self.box_slot(node.id, ast.Load())
        if slot is not None:
            return slot
        if node.id in self.renames:
            return ast.Name(self.renames[node.id], ast.Load())
        return node

    def rewrite_call(self, node: ast.Call, bound: frozenset[str]) -> ast.expr:
        """Pass the captures first when the call names a nested def."""
        func = node.func
        if (
            not isinstance(func, ast.Name)
            or func.id in bound
            or func.id not in self.visible_defs
        ):
            return super().rewrite_call(node, bound)
        target_def = self.visible_defs[func.id]
        caps = self._capture_args_for(target_def)
        args = [self.rewrite_expr(arg, bound) for arg in node.args]
        keywords = [
            ast.keyword(kw.arg, self.rewrite_expr(kw.value, bound))
            for kw in node.keywords
        ]
        return ast.Call(
            ast.Name(target_def.hoisted_name, ast.Load()), [*caps, *args], keywords
        )

    def rewrite_own_stmt(self, stmt: ast.stmt) -> list[ast.stmt] | None:
        """Drop hoisted defs, and handle ``f = nested``, ``x: T``, and ``del``."""
        if isinstance(stmt, (ast.Nonlocal, ast.FunctionDef, ast.AsyncFunctionDef)):
            return []
        if isinstance(stmt, ast.Assign):
            return self._assign_def_value(stmt)
        if isinstance(stmt, ast.AnnAssign):
            return self._rewrite_ann_assign(stmt)
        if isinstance(stmt, ast.Delete):
            return self._rewrite_delete(stmt)
        return None

    def _assign_def_value(self, stmt: ast.Assign) -> list[ast.stmt] | None:
        """Return ``f: Callable[...] = lambda ...`` for ``f = nested``."""
        target = stmt.targets[0]
        if (
            len(stmt.targets) != 1
            or not isinstance(target, ast.Name)
            or target.id in self.boxed_names
            or not isinstance(stmt.value, ast.Name)
            or stmt.value.id not in self.visible_defs
        ):
            return None
        target_def = self.visible_defs[stmt.value.id]
        fn = _fn_node(target_def)
        if not self.cap_order[target_def] and not _has_plain_list_param(fn):
            return None
        ann = _callable_type_for(fn, self.ctx)
        lam = self._def_as_value(stmt.value, target_def)
        return [ast.AnnAssign(target, ann, lam, simple=1)]

    def _rewrite_ann_assign(self, stmt: ast.AnnAssign) -> list[ast.stmt]:
        value = None if stmt.value is None else self.rewrite_expr(stmt.value)
        slot = (
            self.box_slot(stmt.target.id, ast.Store())
            if isinstance(stmt.target, ast.Name)
            else None
        )
        if slot is None:
            stmt.value = value
            return [stmt]
        return [] if value is None else [ast.Assign([slot], value)]

    def _rewrite_delete(self, stmt: ast.Delete) -> list[ast.stmt]:
        """Read a boxed name into a ``$held`` name, and delete that name."""
        out: list[ast.stmt] = []
        for target in stmt.targets:
            slot = (
                self.box_slot(target.id, ast.Load())
                if isinstance(target, ast.Name)
                else None
            )
            if slot is None:
                out.append(ast.Delete([target]))
                continue
            held = self.ctx.new_name("held")
            out.append(ast.Assign([ast.Name(held, ast.Store())], slot))
            out.append(ast.Delete([ast.Name(held, ast.Del())]))
        return out


def _visible_defs_for(scope: _Scope) -> dict[str, _Scope]:
    """Return mapping of nested def names visible from ``scope``."""
    visible: dict[str, _Scope] = {}
    chain: list[_Scope] = []
    cur: _Scope | None = scope
    while cur is not None:
        chain.append(cur)
        cur = cur.parent
    for anc in reversed(chain):
        for name, def_scope in anc.nested_defs.items():
            if name in scope.locals and scope is not anc:
                continue
            visible[name] = def_scope
    return visible


def _infer_scope_types_and_returns(
    root: _Scope,
    fn_scopes: list[_Scope],
    nested_fn_scopes: list[_Scope],
    ctx: Ctx,
) -> dict[_Scope, dict[str, ast.expr]]:
    known = (
        build_known(ctx.module, ctx.enclosing_class)
        if ctx.module is not None
        else _Known()
    )
    local_known = _Known(
        returns=dict(known.returns),
        classes=set(known.classes),
        names=dict(known.names),
        fields=dict(known.fields),
        methods=dict(known.methods),
        records=known.records,
        class_methods=dict(known.class_methods),
        modules=known.modules,
        bound=known.bound,
    )
    scope_types: dict[_Scope, dict[str, ast.expr]] = {}
    for _pass in range(2):
        for s in fn_scopes:
            fn = _fn_node(s)
            outer_types = scope_types.get(s.parent) if s.parent is not None else None
            scope_types[s] = local_types_of(fn, local_known, outer_types)
        for s in nested_fn_scopes:
            fn = _fn_node(s)
            if fn.returns is None:
                inferred = (
                    _infer_yield_return(fn, local_known, scope_types[s], ctx)
                    if has_own_yield(fn.body)
                    else infer_function_return(fn, local_known, scope_types[s])
                )
                if inferred is not None:
                    fn.returns = inferred
            if fn.returns is not None:
                local_known.returns[fn.name] = fn.returns
    for s in nested_fn_scopes:
        fn = _fn_node(s)
        if fn.returns is None:
            ctx.error(
                fn,
                f"cannot infer return type of nested function '{fn.name}'; "
                "add a return type annotation",
            )
    _ = root
    return scope_types


def _select_boxed_vars(
    scopes: list[_Scope],
    var_caps: dict[_Scope, set[tuple[_Scope, str]]],
    scope_types: dict[_Scope, dict[str, ast.expr]],
    ctx: Ctx,
) -> dict[tuple[_Scope, str], tuple[str, str]]:
    captured_by: dict[tuple[_Scope, str], list[_Scope]] = {}
    for s in scopes:
        for cap in sorted(var_caps[s], key=lambda c: (c[0].depth, c[1])):
            captured_by.setdefault(cap, []).append(s)

    boxed_all: dict[tuple[_Scope, str], tuple[str, str]] = {}
    for (owner, var), users in captured_by.items():
        var_type = scope_types.get(owner, {}).get(var)
        needs_box = (
            any(var in u.nonlocals for u in users)
            or owner.assigned_count.get(var, 0) > 1
            or (var in owner.params and owner.assigned_count.get(var, 0) >= 1)
            or var in owner.assigned_in_loop
            or var in owner.assigned_after_def
            or (
                var_type is not None
                and _is_list_type(var_type)
                and (
                    var in owner.list_mutated
                    or any(var in u.list_mutated for u in users)
                )
            )
        )
        if not needs_box:
            continue
        if var_type is None:
            ctx.error(
                owner.node,
                f"cannot infer type of captured variable '{var}'; "
                f"add a type annotation like '{var}: T = ...'",
            )
        field_type = _box_field_type(var_type)
        box_cls = _get_or_create_box_class(field_type, owner.node, ctx)
        box_name = ctx.new_name(f"box_{var}")
        boxed_all[(owner, var)] = (box_name, box_cls)
    return boxed_all


def lower_closure_root(node: ast.AST, ctx: Ctx) -> ast.AST:
    """Hoist nested functions and box mutable/nonlocal/late-bound captures."""
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return node

    root = _Scope(node, None)
    _scan_stmts(root, node.body, in_loop=False, seen_def=False, ctx=ctx)
    scopes = _all_scopes(root)
    var_caps, _ = _resolve_captures(scopes)

    fn_scopes = [
        s for s in scopes if isinstance(s.node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    nested_fn_scopes = [s for s in fn_scopes if s is not root]
    for s in nested_fn_scopes:
        s.hoisted_name = ctx.new_name(f"{node.name}_{_fn_node(s).name}")

    scope_types = _infer_scope_types_and_returns(root, fn_scopes, nested_fn_scopes, ctx)
    boxed_all = _select_boxed_vars(scopes, var_caps, scope_types, ctx)
    cap_order: dict[_Scope, list[tuple[_Scope, str]]] = {
        s: sorted(var_caps[s], key=lambda item: (item[0].depth, item[1]))
        for s in fn_scopes
    }

    scope_param_names: dict[_Scope, dict[tuple[_Scope, str], str]] = {root: {}}
    extra_params: dict[_Scope, list[ast.arg]] = {root: []}
    for s in nested_fn_scopes:
        fn = _fn_node(s)
        own_params = set(s.params)
        param_map: dict[tuple[_Scope, str], str] = {}
        added: list[ast.arg] = []
        for owner, var in cap_order[s]:
            if (owner, var) in boxed_all:
                box_name, box_cls = boxed_all[(owner, var)]
                param_map[(owner, var)] = box_name
                added.append(
                    ast.arg(arg=box_name, annotation=ast.Name(box_cls, ast.Load()))
                )
            else:
                cap_type = scope_types.get(owner, {}).get(var)
                if cap_type is None:
                    ctx.error(
                        fn,
                        f"cannot infer type of captured variable '{var}'; "
                        f"add a type annotation like '{var}: T = ...'",
                    )
                pname = (
                    ctx.new_name("self")
                    if var == "self"
                    else (ctx.new_name(var) if var in own_params else var)
                )
                param_map[(owner, var)] = pname
                added.append(
                    ast.arg(arg=pname, annotation=_normalize_param_type(cap_type))
                )
        scope_param_names[s] = param_map
        extra_params[s] = added

    for s in [*nested_fn_scopes, root]:
        fn = _fn_node(s)
        boxed_names = {
            var: box_name
            for (owner, var), (box_name, _) in boxed_all.items()
            if owner is s or (owner, var) in var_caps[s]
        }
        renames = {
            var: pname
            for (owner, var), pname in scope_param_names[s].items()
            if (owner, var) not in boxed_all and pname != var
        }
        rewriter = _ClosureRewriter(
            s,
            boxed_names=boxed_names,
            renames=renames,
            visible_defs=_visible_defs_for(s),
            cap_order=cap_order,
            boxed_all=boxed_all,
            scope_param_names=scope_param_names,
            ctx=ctx,
        )
        new_body = rewriter.rewrite_stmts(fn.body)
        prologue: list[ast.stmt] = []
        for (owner, var), (box_name, box_cls) in boxed_all.items():
            if owner is not s:
                continue
            prologue.append(
                ast.Assign(
                    [ast.Name(box_name, ast.Store())],
                    ast.Call(ast.Name(box_cls, ast.Load()), [], []),
                )
            )
            if var in s.params:
                prologue.append(
                    ast.Assign(
                        [_box_attr(box_name, ast.Store())],
                        ast.Name(var, ast.Load()),
                    )
                )
        fn.body = prologue + new_body

    for s in nested_fn_scopes:
        fn = _fn_node(s)
        fn.name = s.hoisted_name
        fn.args.args = extra_params[s] + fn.args.args
        ast.fix_missing_locations(ast.copy_location(fn, fn))
        ctx.add_top_level(fn)

    ast.fix_missing_locations(ast.copy_location(node, node))
    return node


_LIST_GLOBAL_TYPES = frozenset(
    {"int", "str", "float", "bool", "long", "double", "bytes", "object"}
)


def _collect_global_defs(
    tree: ast.Module,
) -> tuple[
    dict[str, ast.AST],
    dict[str, tuple[ast.stmt, ast.expr | None, ast.expr | None]],
]:
    imported: dict[str, ast.AST] = {}
    defs: dict[str, tuple[ast.stmt, ast.expr | None, ast.expr | None]] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom):
            for alias in stmt.names:
                imported[alias.asname or alias.name] = stmt
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            defs[stmt.target.id] = (stmt, stmt.annotation, stmt.value)
        elif (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
        ):
            defs[stmt.targets[0].id] = (stmt, None, stmt.value)
    return imported, defs


def _is_const_global_literal(expr: ast.expr | None) -> bool:
    """Return True when ``expr`` is a plain literal safe inside ``[expr]``."""
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, (ast.UAdd, ast.USub)):
        expr = expr.operand
    return isinstance(expr, ast.Constant) and expr.value is not None


def _fn_param_types(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
) -> dict[str, ast.expr]:
    """Return annotated parameter types for one function."""
    params: dict[str, ast.expr] = {}
    for arg in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs):
        if arg.annotation is not None:
            params[arg.arg] = arg.annotation
    return params


def _global_write_type(
    stmt: ast.AST,
    name: str,
    known: _Known,
    local_types: dict[str, ast.expr],
) -> ast.expr | None:
    """Return the inferred type of one write to ``name``, if clear."""
    if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
        return stmt.annotation if stmt.target.id == name else None
    if isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
        if stmt.target.id != name:
            return None
        return expr_type_of(stmt.value, known, local_types)
    if isinstance(stmt, ast.Assign):
        if not any(isinstance(t, ast.Name) and t.id == name for t in stmt.targets):
            return None
        if isinstance(stmt.value, ast.Constant) and stmt.value.value is None:
            return None
        return expr_type_of(stmt.value, known, local_types)
    return None


def _infer_global_type_from_writes(
    name: str,
    tree: ast.Module,
    known: _Known,
) -> ast.expr | None:
    """Infer the type of an imported global from typed writes in ``global`` scopes."""
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if name not in function_names(node).globals:
            continue
        local_types = _fn_param_types(node)
        for stmt in own_nodes(node.body):
            found = _global_write_type(stmt, name, known, local_types)
            if found is not None:
                return found
    return None


def _resolve_imported_global(
    name: str,
    origin: ast.AST,
    ann: ast.expr | None,
    tree: ast.Module,
    known: _Known,
    ctx: Ctx,
) -> tuple[ast.AST, ast.expr, ast.expr | None, bool]:
    inferred = (
        ann
        if ann is not None
        else _infer_global_type_from_writes(name, tree, known)
    )
    if inferred is None:
        ctx.error(
            origin,
            f"cannot infer type of imported mutable global '{name}'; "
            "add a type annotation",
        )
    return origin, inferred, None, True


def _resolve_global_type(
    name: str,
    tree: ast.Module,
    imported: dict[str, ast.AST],
    defs: dict[str, tuple[ast.stmt, ast.expr | None, ast.expr | None]],
    known: _Known,
    ctx: Ctx,
) -> tuple[ast.AST, ast.expr, ast.expr | None, bool]:
    """Return ``(origin, inferred_type, init_val, is_imported)`` for ``name``."""
    is_imported = name in imported
    if name not in defs:
        if not is_imported:
            ctx.error(tree, f"global '{name}' must be initialized at module level")
        return _resolve_imported_global(name, imported[name], None, tree, known, ctx)
    stmt, ann, val = defs[name]
    if val is None:
        if not is_imported:
            ctx.error(stmt, f"mutable module global '{name}' must have an initial value")
        return _resolve_imported_global(name, stmt, ann, tree, known, ctx)
    is_none = isinstance(val, ast.Constant) and val.value is None
    if is_none and ann is None:
        ctx.error(
            stmt,
            f"mutable module global '{name}' initialized to None requires "
            "a type annotation such as 'T | None'",
        )
    inferred = ann if ann is not None else expr_type_of(val, known, {})
    if inferred is None:
        ctx.error(
            stmt,
            f"cannot infer type of mutable module global '{name}'; "
            "add a type annotation",
        )
    return stmt, inferred, val, False


def _register_one_global(
    name: str,
    tree: ast.Module,
    imported: dict[str, ast.AST],
    defs: dict[str, tuple[ast.stmt, ast.expr | None, ast.expr | None]],
    known: _Known,
    ctx: Ctx,
) -> None:
    origin, inferred, val, is_imported = _resolve_global_type(
        name, tree, imported, defs, known, ctx
    )
    ctx.global_boxes[name] = f"$glob_{name}"
    use_list = (
        not is_imported
        and ast.unparse(inferred) in _LIST_GLOBAL_TYPES
        and _is_const_global_literal(val)
    )
    if not use_list:
        ctx.global_boxed[name] = _get_or_create_box_class(
            _box_field_type(inferred),
            origin,
            ctx,
            with_init=True,
            cls_name=f"$GBox_{name}",
        )


def prepare_globals(tree: ast.Module, ctx: Ctx) -> None:
    """Validate module globals collected in pass 1 and assign box or list names."""
    ctx.processor = "global_decl"
    imported, defs = _collect_global_defs(tree)
    known = build_known(tree)
    for name in sorted(ctx.global_names):
        _register_one_global(name, tree, imported, defs, known, ctx)
    ctx.processor = ""


def _has_module_def(tree: ast.Module | None, name: str) -> bool:
    if tree is None:
        return False
    for stmt in tree.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            if stmt.target.id == name:
                return True
        elif (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
            and stmt.targets[0].id == name
        ):
            return True
    return False


def _imported_global_names(node: ast.ImportFrom, ctx: Ctx) -> list[str]:
    """Return local names from ``node`` that need an imported-global box decl."""
    names: list[str] = []
    for alias in node.names:
        local = alias.asname or alias.name
        if local in ctx.global_boxes and not _has_module_def(ctx.module, local):
            names.append(local)
    return names


def is_global_decl(node: ast.AST, ctx: Ctx) -> bool:
    """Match a module-level definition or import of a mutable global."""
    if not ctx.global_boxes or ctx.func_stack or ctx.enclosing_class is not None:
        return False
    if isinstance(node, ast.ImportFrom):
        return bool(_imported_global_names(node, ctx))
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id in ctx.global_boxes
    if (
        isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
    ):
        return node.targets[0].id in ctx.global_boxes
    return False


def _make_global_decl(
    name: str,
    ann: ast.expr | None,
    val: ast.expr,
    ctx: Ctx,
) -> ast.AnnAssign | None:
    box_name = ctx.global_boxes[name]
    boxed_cls = ctx.global_boxed.get(name)
    if boxed_cls is not None:
        return ast.AnnAssign(
            target=ast.Name(box_name, ast.Store()),
            annotation=ast.Name(boxed_cls, ast.Load()),
            value=ast.Call(ast.Name(boxed_cls, ast.Load()), [val], []),
            simple=1,
        )
    if ann is None:
        return None
    list_ann = ast.Subscript(ast.Name("list", ast.Load()), ann, ast.Load())
    return ast.AnnAssign(
        target=ast.Name(box_name, ast.Store()),
        annotation=list_ann,
        value=ast.List([val], ast.Load()),
        simple=1,
    )


def lower_global_decl(node: ast.AST, ctx: Ctx) -> ast.AST | list[ast.stmt]:
    """Lower ``count: int = 0`` or ``from other import count`` to a global box."""
    if isinstance(node, ast.ImportFrom):
        decls: list[ast.stmt] = [node]
        decls.extend(
            decl
            for name in _imported_global_names(node, ctx)
            if (decl := _make_global_decl(name, None, ast.Name(name, ast.Load()), ctx))
            is not None
        )
        return decls
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        name = node.target.id
        ann: ast.expr | None = copy.deepcopy(node.annotation)
        val: ast.expr | None = (
            node.value if node.value is not None else ast.Name(name, ast.Load())
        )
    elif (
        isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
    ):
        name = node.targets[0].id
        known = build_known(ctx.module) if ctx.module is not None else _Known()
        ann = expr_type_of(node.value, known, {})
        val = node.value
    else:
        return node
    if val is None:
        return node
    decl = _make_global_decl(name, ann, val, ctx)
    return decl if decl is not None else node


def _glob_sub(box_name: str, mode: ast.expr_context) -> ast.Subscript:
    return ast.Subscript(
        ast.Name(box_name, ast.Load()), ast.Constant(0), mode
    )


class _GlobalRewriter(_ScopedWalker):
    """Rewrite active mutable globals inside one function body."""

    def __init__(self, active_globals: dict[str, str], ctx: Ctx) -> None:
        super().__init__(ctx)
        self.active = active_globals

    def box_slot(self, name: str, mode: ast.expr_context) -> ast.expr | None:
        """Return ``$glob.v`` or ``$glob[0]`` for an active mutable global."""
        box_name = self.active.get(name)
        if box_name is None:
            return None
        if name in self.ctx.global_boxed:
            return _box_attr(box_name, mode)
        return _glob_sub(box_name, mode)

    def rewrite_own_stmt(self, stmt: ast.stmt) -> list[ast.stmt] | None:
        """Keep nested defs, and strip boxed names from ``global``."""
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return [stmt]
        if isinstance(stmt, ast.Global):
            remaining = [name for name in stmt.names if name not in self.active]
            return [ast.Global(remaining)] if remaining else []
        return None


def is_global_refs(node: ast.AST, ctx: Ctx) -> bool:
    """Match any function when the module has mutable ``global`` names."""
    return bool(ctx.global_boxes) and isinstance(
        node, (ast.FunctionDef, ast.AsyncFunctionDef)
    )


def lower_global_refs(node: ast.AST, ctx: Ctx) -> ast.AST:
    """Rewrite reads and writes of module globals inside ``node``."""
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return node
    names = function_names(node)
    hidden = names.locals | names.nonlocals
    active_globals = {
        name: box for name, box in ctx.global_boxes.items() if name not in hidden
    }
    if not active_globals:
        return node
    node.body = _GlobalRewriter(active_globals, ctx).rewrite_stmts(node.body)
    ast.fix_missing_locations(ast.copy_location(node, node))
    return node
