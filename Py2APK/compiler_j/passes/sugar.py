"""Pass-2 processors for Pythonic sugar forms."""

from __future__ import annotations

import ast
import copy
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes.registry import Ctx


class _InlineParams(ast.NodeTransformer):
    """Replace lambda parameter names with fresh target names."""

    def __init__(self, mapping: dict[str, str]) -> None:
        self.mapping = mapping

    def visit_Name(self, node: ast.Name) -> ast.expr:
        target = self.mapping.get(node.id)
        if target is None or not isinstance(node.ctx, ast.Load):
            return node
        return ast.Name(target, ast.Load())


def is_chained_in(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.Compare) or len(node.ops) < 2:
        return False
    return any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops)


def lower_chained_in(node: ast.AST, ctx: Ctx) -> ast.AST:
    if not isinstance(node, ast.Compare):
        return node
    links: list[ast.expr] = []
    left: ast.expr = node.left
    last_idx = len(node.ops) - 1
    for idx, (op, comp) in enumerate(
        zip(node.ops, node.comparators, strict=True)
    ):
        if idx == last_idx:
            links.append(ast.Compare(left, [op], [comp]))
            continue
        if isinstance(comp, (ast.Name, ast.Constant)):
            links.append(ast.Compare(left, [op], [comp]))
            left = copy.deepcopy(comp)
            continue
        held = ctx.new_name("cmp")
        bound = ast.NamedExpr(ast.Name(held, ast.Store()), comp)
        links.append(ast.Compare(left, [op], [bound]))
        left = ast.Name(held, ast.Load())
    return ast.BoolOp(ast.And(), links)


def is_map_multi(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.Call) or node.keywords or len(node.args) < 3:
        return False
    if not isinstance(node.func, ast.Name) or node.func.id != "map":
        return False
    return not any(isinstance(arg, ast.Starred) for arg in node.args)


def lower_map_multi(node: ast.AST, ctx: Ctx) -> ast.AST:
    if not isinstance(node, ast.Call):
        return node
    fn = node.args[0]
    seqs = node.args[1:]
    names = [ctx.new_name("map") for _ in seqs]
    if isinstance(fn, ast.Lambda):
        params = fn.args
        if (
            params.vararg is not None
            or params.kwarg is not None
            or params.kwonlyargs
            or params.defaults
            or len(params.args) != len(seqs)
        ):
            ctx.error(node, "map() lambda arguments do not match sequence count")
        mapping = {
            param.arg: name
            for param, name in zip(params.args, names, strict=True)
        }
        elt: ast.expr = _InlineParams(mapping).visit(fn.body)
    else:
        elt = ast.Call(fn, [ast.Name(name, ast.Load()) for name in names], [])
    target = ast.Tuple([ast.Name(name, ast.Store()) for name in names], ast.Store())
    zipped = ast.Call(ast.Name("zip", ast.Load()), list(seqs), [])
    clause = ast.comprehension(target, zipped, [], 0)
    return ast.ListComp(elt, [clause])


def is_filter_none(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.Call) or node.keywords or len(node.args) != 2:
        return False
    if not isinstance(node.func, ast.Name) or node.func.id != "filter":
        return False
    first = node.args[0]
    return isinstance(first, ast.Constant) and first.value is None


def lower_filter_none(node: ast.AST, ctx: Ctx) -> ast.AST:
    if not isinstance(node, ast.Call):
        return node
    name = ctx.new_name("flt")
    clause = ast.comprehension(
        ast.Name(name, ast.Store()),
        node.args[1],
        [ast.Name(name, ast.Load())],
        0,
    )
    return ast.ListComp(ast.Name(name, ast.Load()), [clause])
