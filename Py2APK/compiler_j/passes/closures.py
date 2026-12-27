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
    infer_function_return,
    iter_elem_type_of,
    local_types_of,
)
from Py2APK.compiler_j.passes.facts import is_eager_call

if TYPE_CHECKING:
    from collections.abc import Callable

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


_LIST_MUTATORS = frozenset(
    {"append", "extend", "insert", "pop", "remove", "clear", "sort", "reverse"}
)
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
        self.params: list[str] = _arg_names(node.args)
        self.nonlocals: set[str] = set()
        self.globals_: set[str] = set()
        self.assigned_count: dict[str, int] = {}
        self.assigned_in_loop: set[str] = set()
        self.assigned_after_def: set[str] = set()
        self.list_mutated: set[str] = set()
        self.reads: set[str] = set()
        self.writes: set[str] = set()
        self.nested_defs: dict[str, _Scope] = {}
        self.hoisted_name: str = ""

    @property
    def locals(self) -> set[str]:
        return (
            set(self.params) | set(self.assigned_count) | set(self.nested_defs)
        ) - self.nonlocals - self.globals_


def _arg_names(args: ast.arguments) -> list[str]:
    names = [a.arg for a in args.posonlyargs + args.args + args.kwonlyargs]
    if args.vararg is not None:
        names.append(args.vararg.arg)
    if args.kwarg is not None:
        names.append(args.kwarg.arg)
    return names


def _has_closure_construct(node: _FnNode) -> bool:
    """Return True if ``node`` contains a nested def, class, or lambda."""
    pending: list[ast.AST] = list(node.body)
    while pending:
        item = pending.pop()
        if isinstance(
            item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
        ):
            return True
        pending.extend(ast.iter_child_nodes(item))
    return False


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
        return
    if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
        scope.list_mutated.add(target.value.id)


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
        if expr.args.defaults or any(d is not None for d in expr.args.kw_defaults):
            ctx.error(
                expr,
                "default arguments on lambdas are not supported; "
                "bind the value in an outer variable or helper function",
            )
        child = _Scope(expr, scope)
        scope.children.append(child)
        _scan_expr(
            child,
            expr.body,
            set(child.params),
            in_loop=False,
            seen_def=False,
            ctx=ctx,
        )
        return
    if isinstance(expr, ast.NamedExpr):
        _scan_expr(
            scope, expr.value, bound, in_loop=in_loop, seen_def=seen_def, ctx=ctx
        )
        _record_assign(scope, expr.target.id, in_loop=in_loop, seen_def=seen_def)
        return
    if (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Attribute)
        and isinstance(expr.func.value, ast.Name)
        and expr.func.attr in _LIST_MUTATORS
        and expr.func.value.id not in bound
    ):
        scope.list_mutated.add(expr.func.value.id)
    if isinstance(expr, ast.ListComp | ast.SetComp | ast.GeneratorExp):
        inner = set(bound)
        for gen in expr.generators:
            _scan_expr(
                scope, gen.iter, inner, in_loop=in_loop, seen_def=seen_def, ctx=ctx
            )
            inner |= _store_names_in(gen.target)
            for test in gen.ifs:
                _scan_expr(
                    scope, test, inner, in_loop=in_loop, seen_def=seen_def, ctx=ctx
                )
        _scan_expr(scope, expr.elt, inner, in_loop=in_loop, seen_def=seen_def, ctx=ctx)
        return
    if isinstance(expr, ast.DictComp):
        inner = set(bound)
        for gen in expr.generators:
            _scan_expr(
                scope, gen.iter, inner, in_loop=in_loop, seen_def=seen_def, ctx=ctx
            )
            inner |= _store_names_in(gen.target)
            for test in gen.ifs:
                _scan_expr(
                    scope, test, inner, in_loop=in_loop, seen_def=seen_def, ctx=ctx
                )
        _scan_expr(scope, expr.key, inner, in_loop=in_loop, seen_def=seen_def, ctx=ctx)
        _scan_expr(
            scope, expr.value, inner, in_loop=in_loop, seen_def=seen_def, ctx=ctx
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
    if isinstance(stmt, ast.Nonlocal):
        scope.nonlocals.update(stmt.names)
        return seen_def
    if isinstance(stmt, ast.Global):
        scope.globals_.update(stmt.names)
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


def _get_or_create_box_class(field_type: ast.expr, origin: ast.AST, ctx: Ctx) -> str:
    key = ast.unparse(field_type)
    existing = ctx.box_classes.get(key)
    if existing is not None:
        return existing
    cls_name = ctx.new_name("Box")
    init_fn = ast.FunctionDef(
        name="__init__",
        args=ast.arguments([], [ast.arg("self")], None, [], [], None, []),
        body=[ast.Pass()],
        decorator_list=[],
        returns=ast.Constant(None),
    )
    cls_def = ast.ClassDef(
        name=cls_name,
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
    ctx.box_classes[key] = cls_name
    return cls_name


def _has_yield_own(body: list[ast.stmt]) -> bool:
    pending: list[ast.AST] = list(body)
    while pending:
        item = pending.pop()
        if isinstance(
            item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
        ):
            continue
        if isinstance(item, (ast.Yield, ast.YieldFrom)):
            return True
        pending.extend(ast.iter_child_nodes(item))
    return False


def _infer_yield_return(
    node: _FnNode, known: _Known, local: dict[str, ast.expr], ctx: Ctx
) -> ast.expr | None:
    pending: list[ast.AST] = list(node.body)
    elem: ast.expr | None = None
    while pending:
        item = pending.pop()
        if isinstance(
            item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
        ):
            continue
        if isinstance(item, ast.Yield) and item.value is not None:
            found = expr_type_of(item.value, known, local)
            if found is not None:
                elem = found
                break
        pending.extend(ast.iter_child_nodes(item))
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


def _rewrite_store_target(
    target: ast.expr, rewrite_expr: Callable[[ast.expr], ast.expr]
) -> ast.expr:
    if isinstance(target, ast.Subscript):
        target.value = rewrite_expr(target.value)
        target.slice = rewrite_expr(target.slice)
        return target
    if isinstance(target, ast.Attribute):
        target.value = rewrite_expr(target.value)
        return target
    return target


def _rewrite_target_with_held(
    target: ast.expr,
    boxed_map: dict[str, str],
    ctx: Ctx,
) -> tuple[ast.expr, list[ast.stmt]]:
    """Replace boxed names in a non-attribute target with ``$held`` temporaries."""
    extra: list[ast.stmt] = []

    def _walk(node: ast.expr) -> ast.expr:
        if isinstance(node, ast.Name) and node.id in boxed_map:
            held = ctx.new_name("held")
            box_name = boxed_map[node.id]
            extra.append(
                ast.Assign(
                    targets=[_box_attr(box_name, ast.Store())],
                    value=ast.Name(held, ast.Load()),
                )
            )
            return ast.Name(held, ast.Store())
        if isinstance(node, ast.Tuple):
            return ast.Tuple([_walk(elt) for elt in node.elts], ast.Store())
        if isinstance(node, ast.List):
            return ast.List([_walk(elt) for elt in node.elts], ast.Store())
        return node

    return _walk(target), extra


class _ClosureRewriter:
    """Rewrite expressions and statements for one scope using resolved captures."""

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
        self.scope = scope
        self.boxed_names = boxed_names
        self.renames = renames
        self.visible_defs = visible_defs
        self.cap_order = cap_order
        self.boxed_all = boxed_all
        self.scope_param_names = scope_param_names
        self.ctx = ctx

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
        if fn.args.defaults or any(d is not None for d in fn.args.kw_defaults):
            self.ctx.error(
                node,
                f"nested function '{fn.name}' with default arguments cannot be "
                "used as a value; wrap it in a helper or pass all arguments",
            )
        caps = self._capture_args_for(target_def)
        if not caps and not _has_plain_list_param(fn):
            return ast.Name(target_def.hoisted_name, ast.Load())
        arg_names = [a.arg for a in fn.args.posonlyargs + fn.args.args]
        lam_args = ast.arguments(
            [], [ast.arg(a) for a in arg_names], None, [], [], None, []
        )
        call = ast.Call(
            ast.Name(target_def.hoisted_name, ast.Load()),
            [*caps, *(ast.Name(a, ast.Load()) for a in arg_names)],
            [],
        )
        return ast.Lambda(lam_args, call)

    def rewrite_expr(self, expr: ast.expr, bound: set[str] | None = None) -> ast.expr:
        bound_set = set() if bound is None else bound
        if isinstance(expr, ast.Name) and isinstance(expr.ctx, ast.Load):
            if expr.id in bound_set:
                return expr
            if expr.id in self.visible_defs:
                return self._def_as_value(expr, self.visible_defs[expr.id])
            if expr.id in self.boxed_names:
                return _box_attr(self.boxed_names[expr.id], ast.Load())
            if expr.id in self.renames:
                return ast.Name(self.renames[expr.id], ast.Load())
            return expr
        if isinstance(expr, ast.Call):
            if (
                isinstance(expr.func, ast.Name)
                and expr.func.id not in bound_set
                and expr.func.id in self.visible_defs
            ):
                target_def = self.visible_defs[expr.func.id]
                caps = self._capture_args_for(target_def)
                new_args = [self.rewrite_expr(a, bound_set) for a in expr.args]
                new_kws = [
                    ast.keyword(kw.arg, self.rewrite_expr(kw.value, bound_set))
                    for kw in expr.keywords
                ]
                return ast.Call(
                    ast.Name(target_def.hoisted_name, ast.Load()),
                    [*caps, *new_args],
                    new_kws,
                )
            expr.func = self.rewrite_expr(expr.func, bound_set)
            expr.args = [self.rewrite_expr(a, bound_set) for a in expr.args]
            for kw in expr.keywords:
                kw.value = self.rewrite_expr(kw.value, bound_set)
            return expr
        if isinstance(expr, ast.Lambda):
            inner_bound = bound_set | set(_arg_names(expr.args))
            expr.body = self.rewrite_expr(expr.body, inner_bound)
            return expr
        if isinstance(expr, ast.ListComp | ast.SetComp | ast.GeneratorExp):
            inner = set(bound_set)
            for gen in expr.generators:
                gen.iter = self.rewrite_expr(gen.iter, inner)
                inner |= _store_names_in(gen.target)
                gen.ifs = [self.rewrite_expr(t, inner) for t in gen.ifs]
            expr.elt = self.rewrite_expr(expr.elt, inner)
            return expr
        if isinstance(expr, ast.DictComp):
            inner = set(bound_set)
            for gen in expr.generators:
                gen.iter = self.rewrite_expr(gen.iter, inner)
                inner |= _store_names_in(gen.target)
                gen.ifs = [self.rewrite_expr(t, inner) for t in gen.ifs]
            expr.key = self.rewrite_expr(expr.key, inner)
            expr.value = self.rewrite_expr(expr.value, inner)
            return expr
        for field_name, val in ast.iter_fields(expr):
            if isinstance(val, ast.expr):
                setattr(expr, field_name, self.rewrite_expr(val, bound_set))
            elif isinstance(val, list):
                setattr(
                    expr,
                    field_name,
                    [
                        self.rewrite_expr(v, bound_set) if isinstance(v, ast.expr) else v
                        for v in val
                    ],
                )
        return expr

    def rewrite_stmts(self, stmts: list[ast.stmt]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for stmt in stmts:
            out.extend(self._rewrite_stmt(stmt))
        return out or [ast.Pass()]

    def _rewrite_assign(self, stmt: ast.Assign) -> list[ast.stmt]:
        if (
            len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
            and stmt.targets[0].id not in self.boxed_names
            and isinstance(stmt.value, ast.Name)
            and stmt.value.id in self.visible_defs
        ):
            target_def = self.visible_defs[stmt.value.id]
            fn = _fn_node(target_def)
            if self.cap_order[target_def] or _has_plain_list_param(fn):
                ann = _callable_type_for(fn, self.ctx)
                lam = self._def_as_value(stmt.value, target_def)
                return [ast.AnnAssign(stmt.targets[0], ann, lam, simple=1)]
        stmt.value = self.rewrite_expr(stmt.value)
        extra: list[ast.stmt] = []
        new_targets: list[ast.expr] = []
        for target in stmt.targets:
            if isinstance(target, ast.Name) and target.id in self.boxed_names:
                new_targets.append(_box_attr(self.boxed_names[target.id], ast.Store()))
            elif isinstance(target, ast.Tuple | ast.List):
                rewritten_t, added = _rewrite_target_with_held(
                    target, self.boxed_names, self.ctx
                )
                new_targets.append(rewritten_t)
                extra.extend(added)
            else:
                new_targets.append(_rewrite_store_target(target, self.rewrite_expr))
        stmt.targets = new_targets
        return [stmt, *extra]

    def _rewrite_compound(self, stmt: ast.stmt) -> list[ast.stmt] | None:
        if isinstance(stmt, (ast.For, ast.AsyncFor)):
            stmt.iter = self.rewrite_expr(stmt.iter)
            stmt.target, extra = _rewrite_target_with_held(
                stmt.target, self.boxed_names, self.ctx
            )
            stmt.body = extra + self.rewrite_stmts(stmt.body)
            if stmt.orelse:
                stmt.orelse = self.rewrite_stmts(stmt.orelse)
            return [stmt]
        if isinstance(stmt, ast.While):
            stmt.test = self.rewrite_expr(stmt.test)
            stmt.body = self.rewrite_stmts(stmt.body)
            if stmt.orelse:
                stmt.orelse = self.rewrite_stmts(stmt.orelse)
            return [stmt]
        if isinstance(stmt, ast.If):
            stmt.test = self.rewrite_expr(stmt.test)
            stmt.body = self.rewrite_stmts(stmt.body)
            if stmt.orelse:
                stmt.orelse = self.rewrite_stmts(stmt.orelse)
            return [stmt]
        if isinstance(stmt, (ast.With, ast.AsyncWith)):
            extra_with: list[ast.stmt] = []
            for item in stmt.items:
                item.context_expr = self.rewrite_expr(item.context_expr)
                if item.optional_vars is not None:
                    item.optional_vars, added = _rewrite_target_with_held(
                        item.optional_vars, self.boxed_names, self.ctx
                    )
                    extra_with.extend(added)
            stmt.body = extra_with + self.rewrite_stmts(stmt.body)
            return [stmt]
        if isinstance(stmt, ast.Try):
            stmt.body = self.rewrite_stmts(stmt.body)
            for handler in stmt.handlers:
                extra_exc: list[ast.stmt] = []
                if handler.name is not None and handler.name in self.boxed_names:
                    box_name = self.boxed_names[handler.name]
                    held = self.ctx.new_name("held")
                    handler.name = held
                    extra_exc.append(
                        ast.Assign(
                            [_box_attr(box_name, ast.Store())],
                            ast.Name(held, ast.Load()),
                        )
                    )
                handler.body = extra_exc + self.rewrite_stmts(handler.body)
            if stmt.orelse:
                stmt.orelse = self.rewrite_stmts(stmt.orelse)
            if stmt.finalbody:
                stmt.finalbody = self.rewrite_stmts(stmt.finalbody)
            return [stmt]
        return None

    def _rewrite_stmt(self, stmt: ast.stmt) -> list[ast.stmt]:
        if isinstance(stmt, (ast.Nonlocal, ast.FunctionDef, ast.AsyncFunctionDef)):
            return []
        compound = self._rewrite_compound(stmt)
        if compound is not None:
            return compound
        if isinstance(stmt, ast.AnnAssign):
            if isinstance(stmt.target, ast.Name) and stmt.target.id in self.boxed_names:
                if stmt.value is None:
                    return []
                box_name = self.boxed_names[stmt.target.id]
                return [
                    ast.Assign(
                        [_box_attr(box_name, ast.Store())],
                        self.rewrite_expr(stmt.value),
                    )
                ]
            if stmt.value is not None:
                stmt.value = self.rewrite_expr(stmt.value)
            return [stmt]
        if isinstance(stmt, ast.Assign):
            return self._rewrite_assign(stmt)
        if isinstance(stmt, ast.AugAssign):
            rhs = self.rewrite_expr(stmt.value)
            if isinstance(stmt.target, ast.Name) and stmt.target.id in self.boxed_names:
                box_name = self.boxed_names[stmt.target.id]
                return [
                    ast.copy_location(
                        ast.AugAssign(_box_attr(box_name, ast.Store()), stmt.op, rhs),
                        stmt,
                    )
                ]
            _rewrite_store_target(stmt.target, self.rewrite_expr)
            stmt.value = rhs
            return [stmt]
        if isinstance(stmt, ast.Delete):
            del_stmts: list[ast.stmt] = []
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id in self.boxed_names:
                    box_name = self.boxed_names[target.id]
                    held = self.ctx.new_name("held")
                    del_stmts.append(
                        ast.Assign(
                            [ast.Name(held, ast.Store())],
                            _box_attr(box_name, ast.Load()),
                        )
                    )
                    del_stmts.append(ast.Delete([ast.Name(held, ast.Del())]))
                else:
                    del_stmts.append(ast.Delete([target]))
            return del_stmts
        for field_name, val in ast.iter_fields(stmt):
            if isinstance(val, ast.expr):
                setattr(stmt, field_name, self.rewrite_expr(val))
            elif isinstance(val, list):
                setattr(
                    stmt,
                    field_name,
                    [
                        self.rewrite_expr(v) if isinstance(v, ast.expr) else v
                        for v in val
                    ],
                )
        return [stmt]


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
                    if _has_yield_own(fn.body)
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


_ALLOWED_GLOBAL_TYPES = frozenset({"int", "str", "float"})


def prepare_globals(tree: ast.Module, ctx: Ctx) -> None:
    """Validate module globals collected in pass 1 and assign 1-item list names."""
    ctx.processor = "global_decl"
    imported: dict[str, ast.AST] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom):
            for alias in stmt.names:
                imported[alias.asname or alias.name] = stmt
    defs: dict[str, tuple[ast.stmt, ast.expr | None, ast.expr | None]] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            defs[stmt.target.id] = (stmt, stmt.annotation, stmt.value)
        elif (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
        ):
            defs[stmt.targets[0].id] = (stmt, None, stmt.value)
    known = build_known(tree)
    for name in sorted(ctx.global_names):
        if name in imported:
            ctx.error(
                imported[name],
                f"cross-module mutable global '{name}' is not supported; "
                "pass a box object or call a helper in that module",
            )
        if name not in defs:
            ctx.error(
                tree,
                f"global '{name}' must be initialized at module level "
                "with int, str, or float",
            )
        stmt, ann, val = defs[name]
        if val is None or (isinstance(val, ast.Constant) and val.value is None):
            ctx.error(
                stmt,
                f"mutable module global '{name}' cannot be None; "
                "only int, str, and float module globals are supported",
            )
        inferred = ann if ann is not None else expr_type_of(val, known, {})
        type_text = ast.unparse(inferred) if inferred is not None else "unknown"
        if type_text not in _ALLOWED_GLOBAL_TYPES:
            ctx.error(
                stmt,
                f"mutable module global '{name}' of type '{type_text}' is not "
                "supported; only int, str, and float module globals are supported",
            )
        ctx.global_boxes[name] = ctx.new_name(f"glob_{name}")
    ctx.processor = ""


def is_global_decl(node: ast.AST, ctx: Ctx) -> bool:
    """Match a module-level definition of a mutable global."""
    if not ctx.global_boxes or ctx.func_stack or ctx.enclosing_class is not None:
        return False
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id in ctx.global_boxes
    if (
        isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
    ):
        return node.targets[0].id in ctx.global_boxes
    return False


def lower_global_decl(node: ast.AST, ctx: Ctx) -> ast.AST:
    """Lower ``count: int = 0`` to ``$glob_count: list[int] = [0]``."""
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        name = node.target.id
        ann = copy.deepcopy(node.annotation)
        val = node.value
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
    if ann is None or val is None:
        return node
    box_name = ctx.global_boxes[name]
    list_ann = ast.Subscript(ast.Name("list", ast.Load()), ann, ast.Load())
    return ast.AnnAssign(
        target=ast.Name(box_name, ast.Store()),
        annotation=list_ann,
        value=ast.List([val], ast.Load()),
        simple=1,
    )


def _glob_sub(box_name: str, mode: ast.expr_context) -> ast.Subscript:
    return ast.Subscript(
        ast.Name(box_name, ast.Load()), ast.Constant(0), mode
    )


def _own_local_names_for_globals(fn: _FnNode) -> tuple[set[str], set[str]]:
    """Return ``(declared_globals, own_locals)`` for ``fn`` (excluding nested defs)."""
    declared: set[str] = set()
    assigned: set[str] = set()
    nonlocals: set[str] = set()
    params = set(_arg_names(fn.args))
    pending: list[ast.AST] = list(fn.body)
    while pending:
        item = pending.pop()
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            assigned.add(item.name)
            continue
        if isinstance(item, (ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(item, ast.Global):
            declared.update(item.names)
            continue
        if isinstance(item, ast.Nonlocal):
            nonlocals.update(item.names)
            continue
        if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store):
            assigned.add(item.id)
        elif isinstance(item, ast.ExceptHandler) and item.name is not None:
            assigned.add(item.name)
        pending.extend(ast.iter_child_nodes(item))
    own_locals = (params | assigned | nonlocals) - declared
    return declared, own_locals


def _rewrite_global_target_with_held(
    target: ast.expr,
    active_globals: dict[str, str],
    ctx: Ctx,
) -> tuple[ast.expr, list[ast.stmt]]:
    extra: list[ast.stmt] = []

    def _walk(node: ast.expr) -> ast.expr:
        if isinstance(node, ast.Name) and node.id in active_globals:
            held = ctx.new_name("held")
            box_name = active_globals[node.id]
            extra.append(
                ast.Assign(
                    targets=[_glob_sub(box_name, ast.Store())],
                    value=ast.Name(held, ast.Load()),
                )
            )
            return ast.Name(held, ast.Store())
        if isinstance(node, ast.Tuple):
            return ast.Tuple([_walk(elt) for elt in node.elts], ast.Store())
        if isinstance(node, ast.List):
            return ast.List([_walk(elt) for elt in node.elts], ast.Store())
        return node

    return _walk(target), extra


class _GlobalRewriter:
    """Rewrite active mutable globals inside one function body to ``$glob[0]``."""

    def __init__(self, active_globals: dict[str, str], ctx: Ctx) -> None:
        self.active = active_globals
        self.ctx = ctx

    def rewrite_expr(self, expr: ast.expr, bound: set[str] | None = None) -> ast.expr:
        bound_set = set() if bound is None else bound
        if isinstance(expr, ast.Name) and isinstance(expr.ctx, ast.Load):
            if expr.id not in bound_set and expr.id in self.active:
                return _glob_sub(self.active[expr.id], ast.Load())
            return expr
        if isinstance(expr, ast.Lambda):
            inner = bound_set | set(_arg_names(expr.args))
            expr.body = self.rewrite_expr(expr.body, inner)
            return expr
        if isinstance(expr, ast.ListComp | ast.SetComp | ast.GeneratorExp):
            inner = set(bound_set)
            for gen in expr.generators:
                gen.iter = self.rewrite_expr(gen.iter, inner)
                inner |= _store_names_in(gen.target)
                gen.ifs = [self.rewrite_expr(t, inner) for t in gen.ifs]
            expr.elt = self.rewrite_expr(expr.elt, inner)
            return expr
        if isinstance(expr, ast.DictComp):
            inner = set(bound_set)
            for gen in expr.generators:
                gen.iter = self.rewrite_expr(gen.iter, inner)
                inner |= _store_names_in(gen.target)
                gen.ifs = [self.rewrite_expr(t, inner) for t in gen.ifs]
            expr.key = self.rewrite_expr(expr.key, inner)
            expr.value = self.rewrite_expr(expr.value, inner)
            return expr
        for field_name, val in ast.iter_fields(expr):
            if isinstance(val, ast.expr):
                setattr(expr, field_name, self.rewrite_expr(val, bound_set))
            elif isinstance(val, list):
                setattr(
                    expr,
                    field_name,
                    [
                        self.rewrite_expr(v, bound_set) if isinstance(v, ast.expr) else v
                        for v in val
                    ],
                )
        return expr

    def rewrite_stmts(self, stmts: list[ast.stmt]) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for stmt in stmts:
            out.extend(self._rewrite_stmt(stmt))
        return out or [ast.Pass()]

    def _rewrite_compound(self, stmt: ast.stmt) -> list[ast.stmt] | None:
        if isinstance(stmt, (ast.For, ast.AsyncFor)):
            stmt.iter = self.rewrite_expr(stmt.iter)
            stmt.target, extra = _rewrite_global_target_with_held(
                stmt.target, self.active, self.ctx
            )
            stmt.body = extra + self.rewrite_stmts(stmt.body)
            if stmt.orelse:
                stmt.orelse = self.rewrite_stmts(stmt.orelse)
            return [stmt]
        if isinstance(stmt, ast.While):
            stmt.test = self.rewrite_expr(stmt.test)
            stmt.body = self.rewrite_stmts(stmt.body)
            if stmt.orelse:
                stmt.orelse = self.rewrite_stmts(stmt.orelse)
            return [stmt]
        if isinstance(stmt, ast.If):
            stmt.test = self.rewrite_expr(stmt.test)
            stmt.body = self.rewrite_stmts(stmt.body)
            if stmt.orelse:
                stmt.orelse = self.rewrite_stmts(stmt.orelse)
            return [stmt]
        if isinstance(stmt, (ast.With, ast.AsyncWith)):
            extra_with: list[ast.stmt] = []
            for item in stmt.items:
                item.context_expr = self.rewrite_expr(item.context_expr)
                if item.optional_vars is not None:
                    item.optional_vars, added = _rewrite_global_target_with_held(
                        item.optional_vars, self.active, self.ctx
                    )
                    extra_with.extend(added)
            stmt.body = extra_with + self.rewrite_stmts(stmt.body)
            return [stmt]
        if isinstance(stmt, ast.Try):
            stmt.body = self.rewrite_stmts(stmt.body)
            for handler in stmt.handlers:
                extra_exc: list[ast.stmt] = []
                if handler.name is not None and handler.name in self.active:
                    held = self.ctx.new_name("held")
                    box_name = self.active[handler.name]
                    handler.name = held
                    extra_exc.append(
                        ast.Assign(
                            [_glob_sub(box_name, ast.Store())],
                            ast.Name(held, ast.Load()),
                        )
                    )
                handler.body = extra_exc + self.rewrite_stmts(handler.body)
            if stmt.orelse:
                stmt.orelse = self.rewrite_stmts(stmt.orelse)
            if stmt.finalbody:
                stmt.finalbody = self.rewrite_stmts(stmt.finalbody)
            return [stmt]
        return None

    def _rewrite_stmt(self, stmt: ast.stmt) -> list[ast.stmt]:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return [stmt]
        if isinstance(stmt, ast.Global):
            remaining = [n for n in stmt.names if n not in self.active]
            return [ast.Global(remaining)] if remaining else []
        compound = self._rewrite_compound(stmt)
        if compound is not None:
            return compound
        if isinstance(stmt, ast.Assign):
            stmt.value = self.rewrite_expr(stmt.value)
            extra: list[ast.stmt] = []
            new_targets: list[ast.expr] = []
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id in self.active:
                    new_targets.append(_glob_sub(self.active[target.id], ast.Store()))
                elif isinstance(target, ast.Tuple | ast.List):
                    rewritten_t, added = _rewrite_global_target_with_held(
                        target, self.active, self.ctx
                    )
                    new_targets.append(rewritten_t)
                    extra.extend(added)
                else:
                    new_targets.append(_rewrite_store_target(target, self.rewrite_expr))
            stmt.targets = new_targets
            return [stmt, *extra]
        if isinstance(stmt, ast.AugAssign):
            rhs = self.rewrite_expr(stmt.value)
            if isinstance(stmt.target, ast.Name) and stmt.target.id in self.active:
                box_name = self.active[stmt.target.id]
                return [
                    ast.copy_location(
                        ast.AugAssign(_glob_sub(box_name, ast.Store()), stmt.op, rhs),
                        stmt,
                    )
                ]
            _rewrite_store_target(stmt.target, self.rewrite_expr)
            stmt.value = rhs
            return [stmt]
        for field_name, val in ast.iter_fields(stmt):
            if isinstance(val, ast.expr):
                setattr(stmt, field_name, self.rewrite_expr(val))
            elif isinstance(val, list):
                setattr(
                    stmt,
                    field_name,
                    [
                        self.rewrite_expr(v) if isinstance(v, ast.expr) else v
                        for v in val
                    ],
                )
        return [stmt]


def is_global_refs(node: ast.AST, ctx: Ctx) -> bool:
    """Match any function when the module has mutable ``global`` names."""
    return bool(ctx.global_boxes) and isinstance(
        node, (ast.FunctionDef, ast.AsyncFunctionDef)
    )


def lower_global_refs(node: ast.AST, ctx: Ctx) -> ast.AST:
    """Rewrite reads and writes of module globals inside ``node``."""
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return node
    _, own_locals = _own_local_names_for_globals(node)
    active_globals = {
        name: box
        for name, box in ctx.global_boxes.items()
        if name not in own_locals
    }
    if not active_globals:
        return node
    node.body = _GlobalRewriter(active_globals, ctx).rewrite_stmts(node.body)
    ast.fix_missing_locations(ast.copy_location(node, node))
    return node
