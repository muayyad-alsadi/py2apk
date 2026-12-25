"""Lower ``await`` inside ``async def`` to statement-level ``_Suspend`` nodes.

Each ``await`` inside an ``async def`` (including async generators) is lifted
into statement position as ``_Suspend(expr)`` while preserving Python's
left-to-right evaluation order, short-circuiting for ``and``/``or``/ternary/
chained comparisons, and ``while ... else`` semantics. Nested function,
class, and lambda scopes are left untouched (pass 2 visits children first,
so nested ``async def`` bodies are lowered in their own pass).
"""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING, TypeVar

from Py2APK.compiler_j.types import _ExitTrue, _Suspend

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes import Ctx

_T = TypeVar("_T", bound=ast.AST)


def _loc(node: _T, origin: ast.AST) -> _T:
    return ast.fix_missing_locations(ast.copy_location(node, origin))


def _suspend(inner: ast.expr, origin: ast.AST) -> _Suspend:
    return _loc(_Suspend(inner), origin)


def _is_nested_scope(node: ast.AST) -> bool:
    return isinstance(
        node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    )


def _has_await_in_node(node: ast.AST) -> bool:
    """Return True if ``node`` contains an unlowered ``ast.Await`` in this scope."""
    if type(node) is ast.Await:
        return True
    if _is_nested_scope(node):
        return False
    return any(_has_await_in_node(child) for child in ast.iter_child_nodes(node))


def _has_await_in_stmts(stmts: list[ast.stmt]) -> bool:
    return any(_has_await_in_node(stmt) for stmt in stmts)


def _is_dotted_name(node: ast.expr) -> bool:
    cur: ast.expr = node
    while isinstance(cur, ast.Attribute):
        cur = cur.value
    return isinstance(cur, ast.Name)


def _is_trivial_pure(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant)


def _bind_temp(
    expr: ast.expr,
    ctx: Ctx,
    pre: list[ast.stmt],
    prefix: str = "aw",
) -> ast.Name:
    name = ctx.new_name(prefix)
    pre.append(_loc(ast.Assign([ast.Name(name, ast.Store())], expr), expr))
    return _loc(ast.Name(name, ast.Load()), expr)


def _lower_seq(
    items: list[ast.expr],
    ctx: Ctx,
) -> tuple[list[ast.stmt], list[ast.expr]]:
    """Lower a sequence of expressions left-to-right, preserving eval order."""
    last_aw = -1
    for idx, item in enumerate(items):
        if _has_await_in_node(item):
            last_aw = idx
    if last_aw < 0:
        return ([], items)
    pre: list[ast.stmt] = []
    out: list[ast.expr] = []
    for idx, item in enumerate(items):
        if idx > last_aw:
            out.append(item)
            continue
        if _has_await_in_node(item):
            sub_pre, lowered = _lower_expr(item, ctx)
            pre.extend(sub_pre)
            if idx < last_aw and not isinstance(lowered, (ast.Name, ast.Constant)):
                lowered = _bind_temp(lowered, ctx, pre)
            out.append(lowered)
            continue
        if _is_trivial_pure(item):
            out.append(item)
        else:
            out.append(_bind_temp(item, ctx, pre, "ev"))
    return (pre, out)


def _lower_boolop(node: ast.BoolOp, ctx: Ctx) -> tuple[list[ast.stmt], ast.expr]:
    pre0, v0 = _lower_expr(node.values[0], ctx)
    if not any(_has_await_in_node(v) for v in node.values[1:]):
        return (pre0, _loc(ast.BoolOp(node.op, [v0, *node.values[1:]]), node))
    tmp = ctx.new_name("bool")
    stmts: list[ast.stmt] = [
        *pre0,
        _loc(ast.Assign([ast.Name(tmp, ast.Store())], v0), node.values[0]),
    ]
    is_and = isinstance(node.op, ast.And)
    tail: list[ast.stmt] = []
    for value in reversed(node.values[1:]):
        sub_pre, lowered = _lower_expr(value, ctx)
        branch_body: list[ast.stmt] = [
            *sub_pre,
            _loc(ast.Assign([ast.Name(tmp, ast.Store())], lowered), value),
            *tail,
        ]
        cond: ast.expr = _loc(ast.Name(tmp, ast.Load()), value)
        if not is_and:
            cond = _loc(ast.UnaryOp(ast.Not(), cond), value)
        tail = [_loc(ast.If(cond, branch_body, []), value)]
    stmts.extend(tail)
    return (stmts, _loc(ast.Name(tmp, ast.Load()), node))


def _lower_ifexp(node: ast.IfExp, ctx: Ctx) -> tuple[list[ast.stmt], ast.expr]:
    pre_t, test = _lower_expr(node.test, ctx)
    if not _has_await_in_node(node.body) and not _has_await_in_node(node.orelse):
        return (pre_t, _loc(ast.IfExp(test, node.body, node.orelse), node))
    tmp = ctx.new_name("ifexp")
    pre_b, body_val = _lower_expr(node.body, ctx)
    pre_o, orelse_val = _lower_expr(node.orelse, ctx)
    if_stmt = _loc(
        ast.If(
            test,
            [*pre_b, _loc(ast.Assign([ast.Name(tmp, ast.Store())], body_val), node.body)],
            [
                *pre_o,
                _loc(ast.Assign([ast.Name(tmp, ast.Store())], orelse_val), node.orelse),
            ],
        ),
        node,
    )
    return ([*pre_t, if_stmt], _loc(ast.Name(tmp, ast.Load()), node))


def _lower_compare(node: ast.Compare, ctx: Ctx) -> tuple[list[ast.stmt], ast.expr]:
    if len(node.ops) == 1:
        pre, pair = _lower_seq([node.left, node.comparators[0]], ctx)
        return (pre, _loc(ast.Compare(pair[0], node.ops, [pair[1]]), node))
    if not any(_has_await_in_node(c) for c in node.comparators[1:]):
        pre, pair = _lower_seq([node.left, node.comparators[0]], ctx)
        return (
            pre,
            _loc(ast.Compare(pair[0], node.ops, [pair[1], *node.comparators[1:]]), node),
        )
    pre: list[ast.stmt] = []
    pre_l, left_val = _lower_expr(node.left, ctx)
    pre.extend(pre_l)
    if not isinstance(left_val, (ast.Name, ast.Constant)):
        left_val = _bind_temp(left_val, ctx, pre, "cmp")
    res = ctx.new_name("cmpres")
    steps: list[tuple[ast.cmpop, ast.expr, str | None]] = []
    for idx, (op, comp) in enumerate(zip(node.ops, node.comparators, strict=True)):
        hold = ctx.new_name("cmp") if idx < len(node.ops) - 1 else None
        steps.append((op, comp, hold))
    prev_names: list[ast.expr] = [left_val]
    for _op, comp, hold in steps[:-1]:
        if hold is not None:
            prev_names.append(_loc(ast.Name(hold, ast.Load()), comp))
    tail: list[ast.stmt] = []
    for idx in range(len(steps) - 1, -1, -1):
        op, comp, hold = steps[idx]
        sub_pre, comp_val = _lower_expr(comp, ctx)
        step_stmts: list[ast.stmt] = [*sub_pre]
        if hold is not None:
            step_stmts.append(
                _loc(ast.Assign([ast.Name(hold, ast.Store())], comp_val), comp)
            )
            rhs: ast.expr = _loc(ast.Name(hold, ast.Load()), comp)
        else:
            rhs = comp_val
        lhs = prev_names[idx]
        if isinstance(lhs, ast.Name):
            lhs = _loc(ast.Name(lhs.id, ast.Load()), lhs)
        cmp_expr = _loc(ast.Compare(lhs, [op], [rhs]), comp)
        step_stmts.append(_loc(ast.Assign([ast.Name(res, ast.Store())], cmp_expr), comp))
        if tail:
            step_stmts.append(
                _loc(ast.If(_loc(ast.Name(res, ast.Load()), comp), tail, []), comp)
            )
        tail = step_stmts
    pre.extend(tail)
    return (pre, _loc(ast.Name(res, ast.Load()), node))


def _lower_comprehension(
    node: ast.ListComp | ast.SetComp | ast.DictComp,
    ctx: Ctx,
) -> tuple[list[ast.stmt], ast.expr]:
    out_name = ctx.new_name("comp")
    if isinstance(node, ast.ListComp):
        init_val: ast.expr = _loc(ast.List([], ast.Load()), node)
        inner_body: list[ast.stmt] = [
            _loc(
                ast.Expr(
                    ast.Call(
                        ast.Attribute(ast.Name(out_name, ast.Load()), "append", ast.Load()),
                        [node.elt],
                        [],
                    )
                ),
                node.elt,
            )
        ]
    elif isinstance(node, ast.SetComp):
        init_val = _loc(ast.Call(ast.Name("set", ast.Load()), [], []), node)
        inner_body = [
            _loc(
                ast.Expr(
                    ast.Call(
                        ast.Attribute(ast.Name(out_name, ast.Load()), "add", ast.Load()),
                        [node.elt],
                        [],
                    )
                ),
                node.elt,
            )
        ]
    else:
        init_val = _loc(ast.Dict([], []), node)
        inner_body = [
            _loc(
                ast.Assign(
                    [ast.Subscript(ast.Name(out_name, ast.Load()), node.key, ast.Store())],
                    node.value,
                ),
                node.key,
            )
        ]
    body: list[ast.stmt] = list(inner_body)
    for gen in reversed(node.generators):
        for cond in reversed(gen.ifs):
            body = [_loc(ast.If(cond, body, []), cond)]
        loop_stmt: ast.stmt = (
            ast.AsyncFor(gen.target, gen.iter, body, [])
            if gen.is_async
            else ast.For(gen.target, gen.iter, body, [])
        )
        body = [_loc(loop_stmt, gen.iter)]
    init_stmt = _loc(ast.Assign([ast.Name(out_name, ast.Store())], init_val), node)
    stmts = _lower_stmts([init_stmt, *body], ctx)
    return (stmts, _loc(ast.Name(out_name, ast.Load()), node))


def _is_cast_call(node: ast.Call) -> bool:
    if len(node.args) != 2 or node.keywords:
        return False
    func = node.func
    if isinstance(func, ast.Name) and func.id == "cast":
        return True
    return (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id == "typing"
        and func.attr == "cast"
    )


def _lower_call(node: ast.Call, ctx: Ctx) -> tuple[list[ast.stmt], ast.expr]:
    if _is_cast_call(node):
        pre, val = _lower_expr(node.args[1], ctx)
        return (pre, _loc(ast.Call(node.func, [node.args[0], val], []), node))
    seq: list[ast.expr] = []
    func = node.func
    func_mode = "keep"
    if isinstance(func, ast.Attribute):
        any_arg_await = any(_has_await_in_node(a) for a in node.args) or any(
            _has_await_in_node(k.value) for k in node.keywords
        )
        if _has_await_in_node(func.value) or (
            any_arg_await and not _is_dotted_name(func.value)
        ):
            func_mode = "attr_value"
            seq.append(func.value)
    elif not isinstance(func, ast.Name):
        func_mode = "func"
        seq.append(func)
    seq.extend(arg.value if isinstance(arg, ast.Starred) else arg for arg in node.args)
    seq.extend(kw.value for kw in node.keywords)
    pre, lowered = _lower_seq(seq, ctx)
    pos = 0
    if func_mode == "attr_value" and isinstance(func, ast.Attribute):
        new_func: ast.expr = _loc(
            ast.Attribute(lowered[pos], func.attr, ast.Load()), func
        )
        pos += 1
    elif func_mode == "func":
        new_func = lowered[pos]
        pos += 1
    else:
        new_func = func
    new_args: list[ast.expr] = []
    for arg in node.args:
        val = lowered[pos]
        pos += 1
        if isinstance(arg, ast.Starred):
            new_args.append(_loc(ast.Starred(val, ast.Load()), arg))
        else:
            new_args.append(val)
    new_kws: list[ast.keyword] = []
    for kw in node.keywords:
        val = lowered[pos]
        pos += 1
        new_kws.append(_loc(ast.keyword(kw.arg, val), kw))
    rebuilt = _loc(ast.Call(new_func, new_args, new_kws), node)
    if (
        isinstance(new_func, ast.Attribute)
        and isinstance(new_func.value, ast.Name)
        and new_func.value.id == "asyncio"
        and new_func.attr == "to_thread"
        and new_args
    ):
        inner = ast.Call(new_args[0], list(new_args[1:]), list(new_kws))
        lam = ast.Lambda(ast.arguments([], [], None, [], [], None, []), inner)
        rebuilt = _loc(
            ast.Call(
                ast.Attribute(new_func.value, "_to_thread", ast.Load()),
                [lam],
                [],
            ),
            node,
        )
    return (pre, rebuilt)


def _lower_slice(node: ast.Slice, ctx: Ctx) -> tuple[list[ast.stmt], ast.Slice]:
    parts: list[ast.expr] = []
    slots: list[str] = []
    for name in ("lower", "upper", "step"):
        val = getattr(node, name)
        if val is not None:
            parts.append(val)
            slots.append(name)
    pre, lowered = _lower_seq(parts, ctx)
    mapping = dict(zip(slots, lowered, strict=True))
    return (
        pre,
        _loc(
            ast.Slice(mapping.get("lower"), mapping.get("upper"), mapping.get("step")),
            node,
        ),
    )


def _lower_dict(node: ast.Dict, ctx: Ctx) -> tuple[list[ast.stmt], ast.expr]:
    seq: list[ast.expr] = []
    for k, v in zip(node.keys, node.values, strict=True):
        if k is not None:
            seq.append(k)
        seq.append(v)
    pre, lowered = _lower_seq(seq, ctx)
    pos = 0
    new_keys: list[ast.expr | None] = []
    new_vals: list[ast.expr] = []
    for k in node.keys:
        if k is not None:
            new_keys.append(lowered[pos])
            pos += 1
        else:
            new_keys.append(None)
        new_vals.append(lowered[pos])
        pos += 1
    return (pre, _loc(ast.Dict(new_keys, new_vals), node))


def _lower_joined_str(node: ast.JoinedStr, ctx: Ctx) -> tuple[list[ast.stmt], ast.expr]:
    seq: list[ast.expr] = []
    for part in node.values:
        if isinstance(part, ast.FormattedValue):
            seq.append(part.value)
            if part.format_spec is not None:
                seq.append(part.format_spec)
    pre, lowered = _lower_seq(seq, ctx)
    pos = 0
    new_parts: list[ast.expr] = []
    for part in node.values:
        if isinstance(part, ast.FormattedValue):
            val = lowered[pos]
            pos += 1
            spec = None
            if part.format_spec is not None:
                spec = lowered[pos]
                pos += 1
            new_parts.append(
                _loc(ast.FormattedValue(val, part.conversion, spec), part)
            )
        else:
            new_parts.append(part)
    return (pre, _loc(ast.JoinedStr(new_parts), node))


def _lower_subscript_expr(expr: ast.Subscript, ctx: Ctx) -> tuple[list[ast.stmt], ast.expr]:
    if isinstance(expr.slice, ast.Slice):
        pre_v, val = _lower_expr(expr.value, ctx)
        if _has_await_in_node(expr.slice) and not isinstance(
            val, (ast.Name, ast.Constant)
        ):
            val = _bind_temp(val, ctx, pre_v, "ev")
        pre_s, sl = _lower_slice(expr.slice, ctx)
        return ([*pre_v, *pre_s], _loc(ast.Subscript(val, sl, expr.ctx), expr))
    pre, pair = _lower_seq([expr.value, expr.slice], ctx)
    return (pre, _loc(ast.Subscript(pair[0], pair[1], expr.ctx), expr))


def _lower_simple_expr(expr: ast.expr, ctx: Ctx) -> tuple[list[ast.stmt], ast.expr] | None:
    if isinstance(expr, ast.BinOp):
        pre, pair = _lower_seq([expr.left, expr.right], ctx)
        return (pre, _loc(ast.BinOp(pair[0], expr.op, pair[1]), expr))
    if isinstance(expr, ast.UnaryOp):
        pre, op_val = _lower_expr(expr.operand, ctx)
        return (pre, _loc(ast.UnaryOp(expr.op, op_val), expr))
    if isinstance(expr, ast.Attribute):
        pre, val = _lower_expr(expr.value, ctx)
        return (pre, _loc(ast.Attribute(val, expr.attr, expr.ctx), expr))
    if isinstance(expr, ast.Subscript):
        return _lower_subscript_expr(expr, ctx)
    if isinstance(expr, ast.List):
        pre, elts = _lower_seq(expr.elts, ctx)
        return (pre, _loc(ast.List(elts, expr.ctx), expr))
    if isinstance(expr, ast.Tuple):
        pre, elts = _lower_seq(expr.elts, ctx)
        return (pre, _loc(ast.Tuple(elts, expr.ctx), expr))
    if isinstance(expr, ast.Set):
        pre, elts = _lower_seq(expr.elts, ctx)
        return (pre, _loc(ast.Set(elts), expr))
    if isinstance(expr, ast.Dict):
        return _lower_dict(expr, ctx)
    if isinstance(expr, ast.JoinedStr):
        return _lower_joined_str(expr, ctx)
    if isinstance(expr, ast.FormattedValue):
        parts = [expr.value] + ([expr.format_spec] if expr.format_spec else [])
        pre, lowered = _lower_seq(parts, ctx)
        spec = lowered[1] if expr.format_spec is not None else None
        return (pre, _loc(ast.FormattedValue(lowered[0], expr.conversion, spec), expr))
    if isinstance(expr, ast.Starred):
        pre, val = _lower_expr(expr.value, ctx)
        return (pre, _loc(ast.Starred(val, expr.ctx), expr))
    if isinstance(expr, ast.Yield):
        if expr.value is None:
            return ([], expr)
        if type(expr.value) is ast.Await:
            pre, inner = _lower_expr(expr.value.value, ctx)
            return (pre, _loc(ast.Yield(_suspend(inner, expr.value)), expr))
        pre, val = _lower_expr(expr.value, ctx)
        return (pre, _loc(ast.Yield(val), expr))
    return None


def _lower_expr(expr: ast.expr, ctx: Ctx) -> tuple[list[ast.stmt], ast.expr]:
    if not _has_await_in_node(expr):
        return ([], expr)
    if type(expr) is ast.Await:
        pre, inner = _lower_expr(expr.value, ctx)
        name = _bind_temp(_suspend(inner, expr), ctx, pre, "aw")
        return (pre, name)
    if isinstance(expr, _ExitTrue):
        if type(expr.value) is ast.Await:
            pre, inner = _lower_expr(expr.value.value, ctx)
            et = _loc(_ExitTrue(value=_suspend(inner, expr.value)), expr)
            name = _bind_temp(et, ctx, pre, "ex")
            return (pre, name)
        pre, inner = _lower_expr(expr.value, ctx)
        return (pre, _loc(_ExitTrue(value=inner), expr))
    if isinstance(expr, ast.BoolOp):
        return _lower_boolop(expr, ctx)
    if isinstance(expr, ast.IfExp):
        return _lower_ifexp(expr, ctx)
    if isinstance(expr, ast.Compare):
        return _lower_compare(expr, ctx)
    if isinstance(expr, (ast.ListComp, ast.SetComp, ast.DictComp)):
        return _lower_comprehension(expr, ctx)
    if isinstance(expr, ast.NamedExpr):
        pre, val = _lower_expr(expr.value, ctx)
        pre.append(
            _loc(ast.Assign([ast.Name(expr.target.id, ast.Store())], val), expr)
        )
        return (pre, _loc(ast.Name(expr.target.id, ast.Load()), expr))
    if isinstance(expr, ast.Call):
        return _lower_call(expr, ctx)
    simple = _lower_simple_expr(expr, ctx)
    if simple is not None:
        return simple
    ctx.error(expr, f"await is not supported inside {type(expr).__name__}")
    return ([], expr)


def _lower_target(target: ast.expr, ctx: Ctx) -> tuple[list[ast.stmt], ast.expr]:
    if not _has_await_in_node(target):
        return ([], target)
    if isinstance(target, ast.Attribute):
        pre, val = _lower_expr(target.value, ctx)
        return (pre, _loc(ast.Attribute(val, target.attr, target.ctx), target))
    if isinstance(target, ast.Subscript):
        if isinstance(target.slice, ast.Slice):
            pre_v, val = _lower_expr(target.value, ctx)
            if _has_await_in_node(target.slice) and not isinstance(
                val, (ast.Name, ast.Constant)
            ):
                val = _bind_temp(val, ctx, pre_v, "ev")
            pre_s, sl = _lower_slice(target.slice, ctx)
            return ([*pre_v, *pre_s], _loc(ast.Subscript(val, sl, target.ctx), target))
        pre, pair = _lower_seq([target.value, target.slice], ctx)
        return (pre, _loc(ast.Subscript(pair[0], pair[1], target.ctx), target))
    if isinstance(target, (ast.Tuple, ast.List)):
        pre: list[ast.stmt] = []
        elts: list[ast.expr] = []
        for elt in target.elts:
            sub_pre, lowered = _lower_target(elt, ctx)
            pre.extend(sub_pre)
            elts.append(lowered)
        cls = ast.Tuple if isinstance(target, ast.Tuple) else ast.List
        return (pre, _loc(cls(elts, target.ctx), target))
    if isinstance(target, ast.Starred):
        pre, val = _lower_target(target.value, ctx)
        return (pre, _loc(ast.Starred(val, target.ctx), target))
    return ([], target)


def _lower_if_test(test: ast.expr, ctx: Ctx) -> tuple[list[ast.stmt], ast.expr]:
    if (
        isinstance(test, ast.UnaryOp)
        and isinstance(test.op, ast.Not)
        and isinstance(test.operand, _ExitTrue)
        and type(test.operand.value) is ast.Await
    ):
        aw = test.operand.value
        pre, inner = _lower_expr(aw.value, ctx)
        et = _loc(_ExitTrue(value=_suspend(inner, aw)), test.operand)
        return (pre, _loc(ast.UnaryOp(ast.Not(), et), test))
    if isinstance(test, _ExitTrue) and type(test.value) is ast.Await:
        aw = test.value
        pre, inner = _lower_expr(aw.value, ctx)
        return (pre, _loc(_ExitTrue(value=_suspend(inner, aw)), test))
    return _lower_expr(test, ctx)


def _lower_assign_stmt(stmt: ast.Assign, ctx: Ctx) -> list[ast.stmt]:
    if (
        len(stmt.targets) == 1
        and isinstance(stmt.targets[0], ast.Name)
        and type(stmt.value) is ast.Await
    ):
        pre, inner = _lower_expr(stmt.value.value, ctx)
        return [*pre, _loc(ast.Assign(stmt.targets, _suspend(inner, stmt.value)), stmt)]
    pre_v, val = _lower_expr(stmt.value, ctx)
    any_t = any(_has_await_in_node(t) for t in stmt.targets)
    if any_t and not isinstance(val, (ast.Name, ast.Constant)):
        val = _bind_temp(val, ctx, pre_v, "av")
    pre_t: list[ast.stmt] = []
    new_targets: list[ast.expr] = []
    for target in stmt.targets:
        sub_pre, lowered = _lower_target(target, ctx)
        pre_t.extend(sub_pre)
        new_targets.append(lowered)
    return [*pre_v, *pre_t, _loc(ast.Assign(new_targets, val), stmt)]


def _lower_ann_assign_stmt(stmt: ast.AnnAssign, ctx: Ctx) -> list[ast.stmt]:
    if stmt.value is None:
        return [stmt]
    if isinstance(stmt.target, ast.Name) and type(stmt.value) is ast.Await:
        pre, inner = _lower_expr(stmt.value.value, ctx)
        return [
            *pre,
            _loc(
                ast.AnnAssign(
                    stmt.target,
                    stmt.annotation,
                    _suspend(inner, stmt.value),
                    stmt.simple,
                ),
                stmt,
            ),
        ]
    pre_v, val = _lower_expr(stmt.value, ctx)
    if _has_await_in_node(stmt.target) and not isinstance(
        val, (ast.Name, ast.Constant)
    ):
        val = _bind_temp(val, ctx, pre_v, "av")
    pre_t, target = _lower_target(stmt.target, ctx)
    if not isinstance(target, (ast.Name, ast.Attribute, ast.Subscript)):
        ctx.error(stmt, "invalid annotated assignment target")
    return [
        *pre_v,
        *pre_t,
        _loc(ast.AnnAssign(target, stmt.annotation, val, stmt.simple), stmt),
    ]


def _lower_while_stmt(stmt: ast.While, ctx: Ctx) -> list[ast.stmt]:
    body = _lower_stmts(stmt.body, ctx)
    orelse = _lower_stmts(stmt.orelse, ctx)
    if not _has_await_in_node(stmt.test):
        return [_loc(ast.While(stmt.test, body, orelse), stmt)]
    pre_t, test = _lower_expr(stmt.test, ctx)
    if not orelse:
        check = _loc(
            ast.If(
                _loc(ast.UnaryOp(ast.Not(), test), stmt.test),
                [_loc(ast.Break(), stmt.test)],
                [],
            ),
            stmt.test,
        )
        return [
            _loc(
                ast.While(
                    _loc(ast.Constant(True), stmt.test),
                    [*pre_t, check, *body],
                    [],
                ),
                stmt,
            )
        ]
    done = ctx.new_name("wdone")
    init = _loc(ast.Assign([ast.Name(done, ast.Store())], ast.Constant(False)), stmt)
    check = _loc(
        ast.If(
            _loc(ast.UnaryOp(ast.Not(), test), stmt.test),
            [
                _loc(
                    ast.Assign([ast.Name(done, ast.Store())], ast.Constant(True)),
                    stmt.test,
                ),
                _loc(ast.Break(), stmt.test),
            ],
            [],
        ),
        stmt.test,
    )
    loop = _loc(
        ast.While(_loc(ast.Constant(True), stmt.test), [*pre_t, check, *body], []),
        stmt,
    )
    after = _loc(ast.If(ast.Name(done, ast.Load()), orelse, []), stmt)
    return [init, loop, after]


def _lower_compound_stmt(stmt: ast.stmt, ctx: Ctx) -> list[ast.stmt] | None:
    if isinstance(stmt, ast.If):
        pre, test = _lower_if_test(stmt.test, ctx)
        return [
            *pre,
            _loc(ast.If(test, _lower_stmts(stmt.body, ctx), _lower_stmts(stmt.orelse, ctx)), stmt),
        ]
    if isinstance(stmt, ast.While):
        return _lower_while_stmt(stmt, ctx)
    if isinstance(stmt, (ast.For, ast.AsyncFor)):
        pre, it = _lower_expr(stmt.iter, ctx)
        body = _lower_stmts(stmt.body, ctx)
        orelse = _lower_stmts(stmt.orelse, ctx)
        built: ast.stmt = (
            ast.AsyncFor(stmt.target, it, body, orelse)
            if isinstance(stmt, ast.AsyncFor)
            else ast.For(stmt.target, it, body, orelse)
        )
        return [*pre, _loc(built, stmt)]
    if isinstance(stmt, (ast.With, ast.AsyncWith)):
        pre: list[ast.stmt] = []
        new_items: list[ast.withitem] = []
        for item in stmt.items:
            sub_pre, expr = _lower_expr(item.context_expr, ctx)
            pre.extend(sub_pre)
            new_items.append(ast.withitem(expr, item.optional_vars))
        body = _lower_stmts(stmt.body, ctx)
        built_w: ast.stmt = (
            ast.AsyncWith(new_items, body)
            if isinstance(stmt, ast.AsyncWith)
            else ast.With(new_items, body)
        )
        return [*pre, _loc(built_w, stmt)]
    if isinstance(stmt, ast.Try):
        handlers = [
            _loc(ast.ExceptHandler(h.type, h.name, _lower_stmts(h.body, ctx)), h)
            for h in stmt.handlers
        ]
        return [
            _loc(
                ast.Try(
                    _lower_stmts(stmt.body, ctx),
                    handlers,
                    _lower_stmts(stmt.orelse, ctx),
                    _lower_stmts(stmt.finalbody, ctx),
                ),
                stmt,
            )
        ]
    return None


def _lower_stmt(stmt: ast.stmt, ctx: Ctx) -> list[ast.stmt]:
    if _is_nested_scope(stmt):
        return [stmt]
    if isinstance(stmt, ast.Expr):
        if type(stmt.value) is ast.Await:
            pre, inner = _lower_expr(stmt.value.value, ctx)
            return [*pre, _loc(ast.Expr(_suspend(inner, stmt.value)), stmt)]
        pre, val = _lower_expr(stmt.value, ctx)
        return [*pre, _loc(ast.Expr(val), stmt)]
    if isinstance(stmt, ast.Assign):
        return _lower_assign_stmt(stmt, ctx)
    if isinstance(stmt, ast.AnnAssign):
        return _lower_ann_assign_stmt(stmt, ctx)
    if isinstance(stmt, ast.AugAssign):
        pre_t, target = _lower_target(stmt.target, ctx)
        if not isinstance(target, (ast.Name, ast.Attribute, ast.Subscript)):
            ctx.error(stmt, "invalid augmented assignment target")
        pre_v, val = _lower_expr(stmt.value, ctx)
        return [*pre_t, *pre_v, _loc(ast.AugAssign(target, stmt.op, val), stmt)]
    if isinstance(stmt, ast.Return):
        if stmt.value is None:
            return [stmt]
        if type(stmt.value) is ast.Await:
            pre, inner = _lower_expr(stmt.value.value, ctx)
            return [*pre, _loc(ast.Return(_suspend(inner, stmt.value)), stmt)]
        pre, val = _lower_expr(stmt.value, ctx)
        return [*pre, _loc(ast.Return(val), stmt)]
    if isinstance(stmt, ast.Raise):
        parts = [p for p in (stmt.exc, stmt.cause) if p is not None]
        pre, lowered = _lower_seq(parts, ctx)
        exc = lowered[0] if stmt.exc is not None else None
        cause = lowered[1 if stmt.exc is not None else 0] if stmt.cause is not None else None
        return [*pre, _loc(ast.Raise(exc, cause), stmt)]
    if isinstance(stmt, ast.Delete):
        pre: list[ast.stmt] = []
        targets: list[ast.expr] = []
        for target in stmt.targets:
            sub_pre, lowered = _lower_target(target, ctx)
            pre.extend(sub_pre)
            targets.append(lowered)
        return [*pre, _loc(ast.Delete(targets), stmt)]
    if isinstance(stmt, ast.Assert):
        pre_t, test = _lower_expr(stmt.test, ctx)
        if stmt.msg is not None and _has_await_in_node(stmt.msg):
            pre_m, msg = _lower_expr(stmt.msg, ctx)
            raised = _loc(
                ast.Raise(ast.Call(ast.Name("AssertionError", ast.Load()), [msg], []), None),
                stmt,
            )
            return [
                *pre_t,
                _loc(ast.If(_loc(ast.UnaryOp(ast.Not(), test), stmt), [*pre_m, raised], []), stmt),
            ]
        return [*pre_t, _loc(ast.Assert(test, stmt.msg), stmt)]
    compound = _lower_compound_stmt(stmt, ctx)
    return compound if compound is not None else [stmt]


def _lower_stmts(stmts: list[ast.stmt], ctx: Ctx) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for stmt in stmts:
        if _has_await_in_node(stmt):
            out.extend(_lower_stmt(stmt, ctx))
        else:
            out.append(stmt)
    return out


def is_await_suspend(node: ast.AST, ctx: Ctx) -> bool:
    """Return True for an ``async def`` that contains an unlowered ``await``."""
    _ = ctx
    return isinstance(node, ast.AsyncFunctionDef) and _has_await_in_stmts(node.body)


def lower_await_suspend(node: ast.AST, ctx: Ctx) -> ast.AST:
    """Lift every ``await`` inside an ``async def`` to statement-level ``_Suspend``."""
    if not isinstance(node, ast.AsyncFunctionDef):
        return node
    node.body = _lower_stmts(node.body, ctx)
    return node
