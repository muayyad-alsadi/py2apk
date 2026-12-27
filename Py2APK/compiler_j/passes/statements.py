"""Pass-2 statement and expression rewrites moved out of the Jasmin writer."""

from __future__ import annotations

import ast
import copy
from typing import TYPE_CHECKING

from Py2APK.compiler_j.types import _ExcArg, _ExitTrue

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes.registry import Ctx


def _call_name(name: str, *arguments: ast.expr) -> ast.Call:
    return ast.Call(ast.Name(name, ast.Load()), list(arguments), [])


class _Renamed(ast.NodeTransformer):
    """Replace names with copies of the expressions that a pattern binds."""

    def __init__(self, bound: dict[str, ast.expr]) -> None:
        self.bound = bound

    def visit_Name(self, node: ast.Name) -> ast.expr:
        replacement = self.bound.get(node.id)
        if replacement is None:
            return node
        return copy.deepcopy(replacement)


def _supported_pattern(pattern: ast.pattern) -> bool:
    if isinstance(pattern, (ast.MatchValue, ast.MatchSingleton)):
        return True
    if isinstance(pattern, ast.MatchOr):
        return all(_supported_pattern(item) for item in pattern.patterns)
    if isinstance(pattern, ast.MatchAs):
        return pattern.pattern is None or _supported_pattern(pattern.pattern)
    if isinstance(pattern, ast.MatchClass):
        return not pattern.patterns and all(
            _supported_pattern(item) for item in pattern.kwd_patterns
        )
    return False


def _class_pattern(
    pattern: ast.MatchClass,
    subject: ast.expr,
    bound: dict[str, ast.expr],
) -> ast.expr:
    tests: list[ast.expr] = [
        _call_name("isinstance", copy.deepcopy(subject), copy.deepcopy(pattern.cls))
    ]
    for name, inner in zip(pattern.kwd_attrs, pattern.kwd_patterns, strict=True):
        value = ast.Attribute(copy.deepcopy(subject), name, ast.Load())
        test = _pattern_test(inner, value, bound)
        if test is not None:
            tests.append(test)
    return tests[0] if len(tests) == 1 else ast.BoolOp(ast.And(), tests)


def _pattern_test(
    pattern: ast.pattern,
    subject: ast.expr,
    bound: dict[str, ast.expr],
) -> ast.expr | None:
    """Return the test for ``pattern``. ``None`` means it always matches."""
    if isinstance(pattern, ast.MatchValue):
        return ast.Compare(
            copy.deepcopy(subject), [ast.Eq()], [copy.deepcopy(pattern.value)]
        )
    if isinstance(pattern, ast.MatchSingleton):
        return ast.Compare(
            copy.deepcopy(subject), [ast.Is()], [ast.Constant(pattern.value)]
        )
    if isinstance(pattern, ast.MatchOr):
        tests = [_pattern_test(item, subject, {}) for item in pattern.patterns]
        found = [test for test in tests if test is not None]
        if len(found) != len(tests):
            return None
        return ast.BoolOp(ast.Or(), found)
    if isinstance(pattern, ast.MatchAs):
        test = None
        if pattern.pattern is not None:
            test = _pattern_test(pattern.pattern, subject, bound)
        if pattern.name is not None:
            bound[pattern.name] = copy.deepcopy(subject)
        return test
    if isinstance(pattern, ast.MatchClass) and not pattern.patterns:
        return _class_pattern(pattern, subject, bound)
    return None


def is_match_statement(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.Match):
        return False
    return all(_supported_pattern(case.pattern) for case in node.cases)


def lower_match_statement(node: ast.AST, ctx: Ctx) -> ast.AST | list[ast.stmt]:
    if not isinstance(node, ast.Match):
        return node
    prefix: list[ast.stmt] = []
    subject: ast.expr = node.subject
    if not isinstance(subject, ast.Name):
        held = ctx.new_name("match")
        prefix.append(ast.Assign([ast.Name(held, ast.Store())], subject))
        subject = ast.Name(held, ast.Load())
    chain: list[ast.stmt] = []
    for case in reversed(node.cases):
        bound: dict[str, ast.expr] = {}
        test = _pattern_test(case.pattern, subject, bound)
        names: list[ast.stmt] = [
            ast.Assign([ast.Name(name, ast.Store())], copy.deepcopy(value))
            for name, value in bound.items()
        ]
        body = names + case.body
        if case.guard is not None:
            guard = _Renamed(bound).visit(case.guard)
            test = guard if test is None else ast.BoolOp(ast.And(), [test, guard])
        if test is None:
            chain = body
            continue
        chain = [ast.If(test, body, chain)]
    return prefix + chain


def is_del_subscript(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.Delete):
        return False
    return any(isinstance(target, ast.Subscript) for target in node.targets)


def lower_del_subscript(node: ast.AST, ctx: Ctx) -> ast.AST | list[ast.stmt]:
    _ = ctx
    if not isinstance(node, ast.Delete):
        return node
    stmts: list[ast.stmt] = []
    for target in node.targets:
        if isinstance(target, ast.Subscript) and isinstance(
            target.slice, ast.Slice
        ):
            store_target = ast.Subscript(target.value, target.slice, ast.Store())
            stmts.append(ast.Assign([store_target], ast.List([], ast.Load())))
        elif isinstance(target, ast.Subscript):
            method = ast.Attribute(target.value, "pop", ast.Load())
            stmts.append(ast.Expr(ast.Call(method, [target.slice], [])))
        else:
            stmts.append(ast.Delete([target]))
    return stmts


def _defines_or_binds_name(
    func: ast.FunctionDef | ast.AsyncFunctionDef, name: str
) -> bool:
    args = func.args
    param_nodes = (*args.posonlyargs, *args.args, *args.kwonlyargs)
    if any(arg.arg == name for arg in param_nodes):
        return True
    if args.vararg is not None and args.vararg.arg == name:
        return True
    if args.kwarg is not None and args.kwarg.arg == name:
        return True
    for stmt in func.body:
        for child in ast.walk(stmt):
            if (
                isinstance(
                    child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
                )
                and child.name == name
            ):
                return True
            if (
                isinstance(child, ast.Name)
                and isinstance(child.ctx, ast.Store)
                and child.id == name
            ):
                return True
    return False


def _is_print_shadowed(ctx: Ctx) -> bool:
    if ctx.module is not None and any(
        isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        and stmt.name == "print"
        for stmt in ctx.module.body
    ):
        return True
    return any(_defines_or_binds_name(func, "print") for func in ctx.func_stack)


def is_spread_print(node: ast.AST, ctx: Ctx) -> bool:
    if not isinstance(node, ast.Call):
        return False
    if not isinstance(node.func, ast.Name) or node.func.id != "print":
        return False
    if _is_print_shadowed(ctx):
        return False
    return any(isinstance(arg, ast.Starred) for arg in node.args)


def _str_call(expr: ast.expr) -> ast.Call:
    return ast.Call(ast.Name("str", ast.Load()), [expr], [])


def lower_spread_print(node: ast.AST, ctx: Ctx) -> ast.AST:
    if not isinstance(node, ast.Call):
        return node
    for keyword in node.keywords:
        if keyword.arg not in {"sep", "end", "flush", "file"}:
            ctx.error(
                node,
                "print() accepts the keywords sep, end, flush, and file",
            )
    setup: list[ast.expr] = []
    parts: list[ast.expr] = []
    plain: list[ast.expr] = []
    for arg in node.args:
        if not isinstance(arg, ast.Starred):
            held_name = ctx.new_name("parg")
            setup.append(ast.NamedExpr(ast.Name(held_name, ast.Store()), arg))
            plain.append(_str_call(ast.Name(held_name, ast.Load())))
            continue
        if plain:
            parts.append(ast.List(plain, ast.Load()))
            plain = []
        if isinstance(arg.value, ast.List) and not arg.value.elts:
            continue
        held_seq = ctx.new_name("pseq")
        raw_item = ctx.new_name("pitem")
        raw_clause = ast.comprehension(
            ast.Name(raw_item, ast.Store()), arg.value, [], is_async=0
        )
        setup.append(
            ast.NamedExpr(
                ast.Name(held_seq, ast.Store()),
                ast.ListComp(ast.Name(raw_item, ast.Load()), [raw_clause]),
            )
        )
        str_item = ctx.new_name("printed")
        str_clause = ast.comprehension(
            ast.Name(str_item, ast.Store()),
            ast.Name(held_seq, ast.Load()),
            [],
            is_async=0,
        )
        parts.append(
            ast.ListComp(_str_call(ast.Name(str_item, ast.Load())), [str_clause])
        )
    if plain:
        parts.append(ast.List(plain, ast.Load()))
    sep_name: str | None = None
    rest: list[ast.keyword] = []
    for keyword in node.keywords:
        kw_name = ctx.new_name("pkw")
        setup.append(ast.NamedExpr(ast.Name(kw_name, ast.Store()), keyword.value))
        if keyword.arg == "sep":
            sep_name = kw_name
        else:
            rest.append(
                ast.keyword(
                    arg=keyword.arg, value=ast.Name(kw_name, ast.Load())
                )
            )
    if not parts:
        joined: ast.expr = ast.Constant("")
    else:
        if sep_name is not None:
            separator: ast.expr = ast.IfExp(
                ast.Compare(
                    ast.Name(sep_name, ast.Load()),
                    [ast.Is()],
                    [ast.Constant(None)],
                ),
                ast.Constant(" "),
                ast.Name(sep_name, ast.Load()),
            )
        else:
            separator = ast.Constant(" ")
        combined = parts[0]
        for part in parts[1:]:
            combined = ast.BinOp(combined, ast.Add(), part)
        joined = ast.Call(
            ast.Attribute(separator, "join", ast.Load()), [combined], []
        )
    if setup:
        joined = ast.Subscript(
            ast.Tuple([*setup, joined], ast.Load()),
            ast.Constant(len(setup)),
            ast.Load(),
        )
    return ast.Call(node.func, [joined], rest)


def is_assert_statement(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    return isinstance(node, ast.Assert)


def lower_assert_statement(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if not isinstance(node, ast.Assert):
        return node
    args: list[ast.expr] = []
    if node.msg is not None:
        args.append(ast.Call(ast.Name("str", ast.Load()), [node.msg], []))
    raised = ast.Raise(
        ast.Call(ast.Name("AssertionError", ast.Load()), args, []),
        None,
    )
    return ast.If(ast.UnaryOp(ast.Not(), node.test), [raised], [])


def is_aug_assign(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.AugAssign):
        return False
    if isinstance(
        node.op, (ast.Add, ast.Mult, ast.BitOr, ast.BitAnd, ast.Sub, ast.BitXor)
    ):
        return False
    if isinstance(node.target, ast.Subscript):
        return not isinstance(node.target.slice, ast.Slice)
    return isinstance(node.target, ast.Attribute)


def lower_aug_assign(node: ast.AST, ctx: Ctx) -> ast.AST | list[ast.stmt]:
    if not isinstance(node, ast.AugAssign):
        return node
    prefix: list[ast.stmt] = []
    target = node.target
    if isinstance(target, ast.Subscript):
        if isinstance(target.value, ast.Name):
            recv = target.value.id
        else:
            recv = ctx.new_name("recv")
            prefix.append(ast.Assign([ast.Name(recv, ast.Store())], target.value))
        if isinstance(target.slice, (ast.Name, ast.Constant)):
            idx_store: ast.expr = target.slice
            idx_load: ast.expr = copy.deepcopy(target.slice)
        else:
            idx_name = ctx.new_name("idx")
            prefix.append(ast.Assign([ast.Name(idx_name, ast.Store())], target.slice))
            idx_store = ast.Name(idx_name, ast.Load())
            idx_load = ast.Name(idx_name, ast.Load())
        store_target: ast.expr = ast.Subscript(
            ast.Name(recv, ast.Load()), idx_store, ast.Store()
        )
        load_target: ast.expr = ast.Subscript(
            ast.Name(recv, ast.Load()), idx_load, ast.Load()
        )
    elif isinstance(target, ast.Attribute):
        if isinstance(target.value, ast.Name):
            recv = target.value.id
        else:
            recv = ctx.new_name("recv")
            prefix.append(ast.Assign([ast.Name(recv, ast.Store())], target.value))
        store_target = ast.Attribute(ast.Name(recv, ast.Load()), target.attr, ast.Store())
        load_target = ast.Attribute(ast.Name(recv, ast.Load()), target.attr, ast.Load())
    else:
        return node
    assign = ast.Assign([store_target], ast.BinOp(load_target, node.op, node.value))
    return [*prefix, assign]


def _divmod_operand(expr: ast.expr, ctx: Ctx) -> tuple[ast.expr, ast.expr]:
    if isinstance(expr, (ast.Name, ast.Constant)):
        return expr, copy.deepcopy(expr)
    held = ctx.new_name("div")
    return ast.NamedExpr(ast.Name(held, ast.Store()), expr), ast.Name(held, ast.Load())


def is_divmod_call(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "divmod"
        and not any(isinstance(arg, ast.Starred) for arg in node.args)
    )


def lower_divmod_call(node: ast.AST, ctx: Ctx) -> ast.AST:
    if not isinstance(node, ast.Call):
        return node
    if len(node.args) != 2 or node.keywords:
        ctx.error(node, "divmod() accepts two numbers")
    left_first, left_second = _divmod_operand(node.args[0], ctx)
    right_first, right_second = _divmod_operand(node.args[1], ctx)
    return ast.Tuple(
        [
            ast.BinOp(left_first, ast.FloorDiv(), right_first),
            ast.BinOp(left_second, ast.Mod(), right_second),
        ],
        ast.Load(),
    )


def _is_simple_constant_rhs(expr: ast.expr) -> bool:
    if isinstance(expr, ast.Constant):
        return True
    return (
        isinstance(expr, ast.UnaryOp)
        and isinstance(expr.op, (ast.USub, ast.UAdd))
        and isinstance(expr.operand, ast.Constant)
        and isinstance(expr.operand.value, (int, float))
        and not isinstance(expr.operand.value, bool)
    )


def is_chained_assign(node: ast.AST, ctx: Ctx) -> bool:
    if ctx.enclosing_function is None:
        return False
    if not isinstance(node, ast.Assign) or len(node.targets) < 2:
        return False
    return not _is_simple_constant_rhs(node.value)


def lower_chained_assign(node: ast.AST, ctx: Ctx) -> ast.AST | list[ast.stmt]:
    if not isinstance(node, ast.Assign) or len(node.targets) < 2:
        return node
    chain = ctx.new_name("chain")
    stmts: list[ast.stmt] = [
        ast.Assign([ast.Name(chain, ast.Store())], node.value),
        *(ast.Assign([target], ast.Name(chain, ast.Load())) for target in node.targets),
    ]
    return stmts


def is_async_with(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    return isinstance(node, ast.AsyncWith)


def _async_with_item(
    item: ast.withitem, body: list[ast.stmt], ctx: Ctx
) -> list[ast.stmt]:
    has_target = item.optional_vars is not None
    mgr = ctx.new_name("mgr")
    entered = ctx.new_name("entered") if has_target else ""
    ok = ctx.new_name("ok")
    exc = ctx.new_name("exc")
    setup_stmts: list[ast.stmt] = []
    aclosing_arg = _aclosing_arg(item.context_expr) if has_target else None
    if aclosing_arg is not None and isinstance(item.context_expr, ast.Call):
        thing_tmp = ctx.new_name("aclosing_thing")
        setup_stmts.append(ast.Assign([ast.Name(thing_tmp, ast.Store())], aclosing_arg))
        mgr_expr: ast.expr = ast.Call(
            item.context_expr.func,
            [ast.Name(thing_tmp, ast.Load())],
            [],
        )
    else:
        thing_tmp = ""
        mgr_expr = item.context_expr
    manager_assign = ast.Assign([ast.Name(mgr, ast.Store())], mgr_expr)
    enter_call = ast.Call(
        ast.Attribute(ast.Name(mgr, ast.Load()), "__aenter__", ast.Load()), [], []
    )
    entered_await = ast.Await(enter_call)
    ok_assign = ast.Assign([ast.Name(ok, ast.Store())], ast.Constant(True))
    target_stmts: list[ast.stmt] = []
    if has_target and aclosing_arg is not None:
        entered_assign: ast.stmt = ast.Expr(entered_await)
        target_stmts.append(
            ast.Assign([item.optional_vars], ast.Name(thing_tmp, ast.Load()))
        )
    elif has_target:
        entered_assign = ast.Assign([ast.Name(entered, ast.Store())], entered_await)
        target_stmts.append(
            ast.Assign([item.optional_vars], ast.Name(entered, ast.Load()))
        )
    else:
        entered_assign = ast.Expr(entered_await)
    exit_call = ast.Call(
        ast.Attribute(ast.Name(mgr, ast.Load()), "__aexit__", ast.Load()),
        [
            _ExcArg(value=ast.Name(exc, ast.Load())),
            ast.Name(exc, ast.Load()),
            ast.Name(exc, ast.Load()),
        ],
        [],
    )
    suppress = ast.UnaryOp(
        ast.Not(), _ExitTrue(value=ast.Await(exit_call))
    )
    handler = ast.ExceptHandler(
        type=ast.Name("BaseException", ast.Load()),
        name=exc,
        body=[
            ast.Assign([ast.Name(ok, ast.Store())], ast.Constant(False)),
            ast.If(suppress, [ast.Raise(None, None)], []),
        ],
    )
    none_exit = ast.Call(
        ast.Attribute(ast.Name(mgr, ast.Load()), "__aexit__", ast.Load()),
        [ast.Constant(None), ast.Constant(None), ast.Constant(None)],
        [],
    )
    final_block = ast.If(
        ast.Name(ok, ast.Load()),
        [ast.Expr(ast.Await(none_exit))],
        [],
    )
    try_node = ast.Try(
        body=target_stmts + body,
        handlers=[handler],
        orelse=[],
        finalbody=[final_block],
    )
    return [*setup_stmts, manager_assign, entered_assign, ok_assign, try_node]


def _aclosing_arg(expr: ast.expr) -> ast.expr | None:
    if not isinstance(expr, ast.Call) or expr.keywords or len(expr.args) != 1:
        return None
    func = expr.func
    if isinstance(func, ast.Name) and func.id == "aclosing":
        return expr.args[0]
    if isinstance(func, ast.Attribute) and func.attr == "aclosing":
        return expr.args[0]
    return None


def _async_with_items(
    items: list[ast.withitem], body: list[ast.stmt], ctx: Ctx
) -> list[ast.stmt]:
    if not items:
        return body
    nested = _async_with_items(items[1:], body, ctx)
    return _async_with_item(items[0], nested, ctx)


def lower_async_with(node: ast.AST, ctx: Ctx) -> ast.AST | list[ast.stmt]:
    if not isinstance(node, ast.AsyncWith):
        return node
    if not ctx.in_async_function:
        ctx.error(node, "async with is only supported inside async def")
    return _async_with_items(node.items, node.body, ctx)
