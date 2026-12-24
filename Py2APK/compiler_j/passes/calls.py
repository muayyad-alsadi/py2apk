"""Pass-2 processors migrated from ``rewrite_calls`` (``_PythonCalls``)."""

from __future__ import annotations

import ast
import copy
import math
from typing import TYPE_CHECKING

from Py2APK.compiler_j.comprehensions import _is_call_to, _listed, _Run
from Py2APK.compiler_j.infer import expr_type_of, iter_elem_type_of
from Py2APK.compiler_j.passes.closures import (
    _enclosing_context,
    _iter_param_type,
    _target_iterator_elem,
)

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes import Ctx

_MATH_VALUES = {
    "math.pi": math.pi,
    "math.e": math.e,
    "math.tau": math.tau,
    "math.inf": math.inf,
    "math.nan": math.nan,
}
_APPLIED = {"abs", "bool", "chr", "float", "int", "len", "ord", "repr", "str"}


def _builtin_applied(function: ast.expr) -> ast.expr | None:
    """Return ``len(_item)`` for ``len``, and ``_item.lower()`` for ``str.lower``."""
    item = ast.Name("_item", ast.Load())
    if isinstance(function, ast.Name) and function.id in _APPLIED:
        return ast.Call(function, [item], [])
    if not isinstance(function, ast.Attribute):
        return None
    if not isinstance(function.value, ast.Name) or function.value.id != "str":
        return None
    return ast.Call(ast.Attribute(item, function.attr, ast.Load()), [], [])


def _key_function(body: ast.expr, where: ast.expr) -> ast.expr:
    made = ast.Lambda(ast.arguments([], [ast.arg("_item")], None, [], [], None, []), body)
    return ast.fix_missing_locations(ast.copy_location(made, where))


def _expand_starred_elts(elts: list[ast.expr]) -> ast.expr:
    """Return ``a + [x] + b`` for starred sequence elements."""
    parts: list[ast.expr] = []
    plain: list[ast.expr] = []
    for item in [*elts, None]:
        if item is not None and not isinstance(item, ast.Starred):
            plain.append(item)
            continue
        if plain:
            parts.append(ast.List(plain, ast.Load()))
            plain = []
        if item is not None:
            parts.append(_listed(item.value))
    joined = parts[0]
    for part in parts[1:]:
        joined = ast.BinOp(joined, ast.Add(), part)
    return joined


def is_starred_sequence(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, (ast.List, ast.Tuple)) or not isinstance(
        node.ctx, ast.Load
    ):
        return False
    return any(isinstance(item, ast.Starred) for item in node.elts)


def lower_starred_sequence(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if not isinstance(node, (ast.List, ast.Tuple)):
        return node
    return _expand_starred_elts(node.elts)


def is_yield_from(node: ast.AST, ctx: Ctx) -> bool:
    if ctx.in_async_function or not isinstance(node, ast.Expr):
        return False
    return isinstance(node.value, ast.YieldFrom)


_YIELD_FROM_ATTR = "_py2apk_yield_from"


def lower_yield_from(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.YieldFrom):
        return node
    # Each loop has a name of its own, because the item types can differ.
    name = f"_yielded{node.lineno}_{node.col_offset}"
    item = ast.Expr(ast.Yield(ast.Name(name, ast.Load())))
    loop = ast.For(ast.Name(name, ast.Store()), node.value.value, [item], [])
    setattr(loop, _YIELD_FROM_ATTR, True)
    return loop


def _is_bound_in_func(name: str, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    args = fn.args
    for param in (*args.posonlyargs, *args.args, *args.kwonlyargs):
        if param.arg == name:
            return True
    if args.vararg is not None and args.vararg.arg == name:
        return True
    if args.kwarg is not None and args.kwarg.arg == name:
        return True
    for stmt in fn.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if stmt.name == name:
                return True
            continue
        for child in ast.walk(stmt):
            if (
                isinstance(child, ast.Name)
                and isinstance(child.ctx, ast.Store)
                and child.id == name
            ):
                return True
    return False


def _is_shadowed_in_ctx(name: str, ctx: Ctx) -> bool:
    for fn in ctx.func_stack:
        if _is_bound_in_func(name, fn):
            return True
    if ctx.module is None:
        return False
    for stmt in ctx.module.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if stmt.name == name:
                return True
        elif isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    return True
        elif isinstance(stmt, ast.AnnAssign):
            if isinstance(stmt.target, ast.Name) and stmt.target.id == name:
                return True
        elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
            for alias in stmt.names:
                if (alias.asname or alias.name) == name:
                    return True
    return False


def _math_aliases(ctx: Ctx) -> set[str]:
    aliases = {"math"}
    if ctx.module is None:
        return aliases
    for stmt in ctx.module.body:
        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                if alias.name == "math" and alias.asname is not None:
                    aliases.add(alias.asname)
    return aliases


def is_math_constant(node: ast.AST, ctx: Ctx) -> bool:
    if (
        not isinstance(node, ast.Attribute)
        or not isinstance(node.ctx, ast.Load)
        or not isinstance(node.value, ast.Name)
        or f"math.{node.attr}" not in _MATH_VALUES
    ):
        return False
    target = node.value.id
    if target not in _math_aliases(ctx):
        return False
    return not any(_is_bound_in_func(target, fn) for fn in ctx.func_stack)


def lower_math_constant(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if not isinstance(node, ast.Attribute):
        return node
    return ast.Constant(_MATH_VALUES[f"math.{node.attr}"])


def is_builtin_key(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.Call):
        return False
    return any(
        kw.arg == "key" and _builtin_applied(kw.value) is not None
        for kw in node.keywords
    )


def lower_builtin_key(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if not isinstance(node, ast.Call):
        return node
    for keyword in node.keywords:
        called = _builtin_applied(keyword.value) if keyword.arg == "key" else None
        if called is not None:
            keyword.value = _key_function(called, keyword.value)
    return node


def is_asyncio_task(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.Call) or len(node.args) != 1 or node.keywords:
        return False
    return _is_call_to(
        node, {"asyncio.create_task", "asyncio.ensure_future", "asyncio.run"}
    )


def lower_asyncio_task(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if not isinstance(node, ast.Call):
        return node
    if _is_call_to(node, {"asyncio.run"}):
        return _Run(node.args[0])
    return node.args[0]


def _dict_comp_from_gen(node: ast.Call) -> ast.DictComp | None:
    """Return ``{k: v for ...}`` for ``dict((k, v) for ...)``."""
    if len(node.args) != 1 or node.keywords:
        return None
    arg = node.args[0]
    if not isinstance(arg, ast.GeneratorExp):
        return None
    if not isinstance(arg.elt, ast.Tuple) or len(arg.elt.elts) != 2:
        return None
    return ast.DictComp(arg.elt.elts[0], arg.elt.elts[1], arg.generators)


def _made_container(node: ast.Call) -> ast.expr | None:
    """Return the literal or the comprehension for ``list(x)`` and its relatives."""
    name = node.func.id if isinstance(node.func, ast.Name) else ""
    if name == "dict" and len(node.args) <= 1:
        comp = _dict_comp_from_gen(node)
        if comp is not None:
            return comp
        keys: list[ast.expr | None] = [None for _ in node.args]
        for keyword in node.keywords:
            named = keyword.arg is not None
            keys.append(ast.Constant(keyword.arg) if named else None)
        values = [*node.args, *(keyword.value for keyword in node.keywords)]
        return ast.Dict(keys, values)
    if name in {"min", "max"} and [item.arg for item in node.keywords] == ["key"]:
        # ``sorted`` keeps the order of equal items, so the first one wins.
        back = ast.keyword("reverse", ast.Constant(name == "max"))
        ready = ast.Call(
            ast.Name("sorted", ast.Load()), node.args, [*node.keywords, back]
        )
        return ast.Subscript(ready, ast.Constant(0), ast.Load())
    if node.keywords:
        return None
    if name == "list" and not node.args:
        return ast.List([], ast.Load())
    if name == "map" and len(node.args) == 2:
        called = _builtin_applied(node.args[0])
        if called is None:
            return None
        loop = ast.comprehension(ast.Name("_item", ast.Store()), node.args[1], [], 0)
        return ast.ListComp(called, [loop])
    if len(node.args) != 1:
        return None
    if name in {"list", "tuple"}:
        return _listed(node.args[0])
    if name == "set":
        listed = _listed(node.args[0])
        return ast.SetComp(listed.elt, listed.generators)
    if name == "reversed":
        back = ast.Slice(None, None, ast.UnaryOp(ast.USub(), ast.Constant(1)))
        return ast.Subscript(_listed(node.args[0]), back, ast.Load())
    return None


def is_made_container(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
        return False
    return node.func.id in {"dict", "min", "max", "list", "tuple", "set", "reversed", "map"}


def lower_made_container(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if not isinstance(node, ast.Call):
        return node
    made = _made_container(node)
    return made if made is not None else node


def is_loaded_dataclass(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.Call):
        return False
    if node.args or len(node.keywords) != 1 or node.keywords[0].arg is not None:
        return False
    source = node.keywords[0].value
    return isinstance(source, ast.Call) and _is_call_to(source, {"json.loads"})


def lower_loaded_dataclass(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if not isinstance(node, ast.Call):
        return node
    source = node.keywords[0].value
    if not isinstance(source, ast.Call):
        return node
    factory = ast.Attribute(node.func, "from_json", ast.Load())
    return ast.Call(factory, source.args, source.keywords)


def is_dataclass_dumps(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.Call) or not node.args:
        return False
    if not _is_call_to(node, {"json.dumps", "dumps"}):
        return False
    first = node.args[0]
    return (
        isinstance(first, ast.Call)
        and len(first.args) == 1
        and ast.unparse(first.func) == "asdict"
    )


def lower_dataclass_dumps(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if not isinstance(node, ast.Call):
        return node
    first = node.args[0]
    if not isinstance(first, ast.Call):
        return node
    node.args[0] = first.args[0]
    return node


def _reads_all_items(func: ast.expr) -> bool:
    if isinstance(func, ast.Name):
        return func.id == "sorted"
    return isinstance(func, ast.Attribute) and func.attr in {"join", "extend"}


def is_reads_all_items(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    return (
        isinstance(node, ast.Call)
        and bool(node.args)
        and _reads_all_items(node.func)
        and isinstance(node.args[0], ast.GeneratorExp)
    )


def lower_reads_all_items(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if not isinstance(node, ast.Call):
        return node
    node.args[0] = _listed(node.args[0])
    return node


def is_iter_builtin(node: ast.AST, ctx: Ctx) -> bool:
    if (
        not isinstance(node, ast.Call)
        or not isinstance(node.func, ast.Name)
        or node.func.id != "iter"
    ):
        return False
    return not _is_shadowed_in_ctx("iter", ctx)


def _callable_return_type(kind: ast.expr | None) -> ast.expr | None:
    if (
        isinstance(kind, ast.Subscript)
        and isinstance(kind.value, ast.Name)
        and kind.value.id == "Callable"
        and isinstance(kind.slice, ast.Tuple)
        and len(kind.slice.elts) == 2
    ):
        return kind.slice.elts[1]
    return None


def _lower_iter_one(node: ast.Call, ctx: Ctx) -> ast.AST:
    source = node.args[0]
    known, local = _enclosing_context(ctx)
    source_type = expr_type_of(source, known, local)
    if (
        isinstance(source_type, ast.Subscript)
        and isinstance(source_type.value, ast.Name)
        and source_type.value.id in {"Iterator", "Generator"}
    ):
        return source
    if (
        isinstance(source_type, ast.Name)
        and (source_type.id, "__iter__") in known.methods
    ):
        return ast.Call(ast.Attribute(source, "__iter__", ast.Load()), [], [])
    iter_type = _iter_param_type(source, known, local, ctx)
    elem_type = iter_elem_type_of(source, known, local) or _target_iterator_elem(ctx)
    if iter_type is None or elem_type is None:
        ctx.error(node, "iter() argument is not a known iterable")
    ctx.ensure_import("collections.abc", "Iterator")
    fn_name = ctx.new_name("iter")
    src_name = ctx.new_name("src")
    item_name = ctx.new_name("item")
    fn_def = ast.FunctionDef(
        name=fn_name,
        args=ast.arguments(
            [], [ast.arg(arg=src_name, annotation=iter_type)], None, [], [], None, []
        ),
        body=[
            ast.For(
                target=ast.Name(item_name, ast.Store()),
                iter=ast.Name(src_name, ast.Load()),
                body=[ast.Expr(ast.Yield(ast.Name(item_name, ast.Load())))],
                orelse=[],
            )
        ],
        decorator_list=[],
        returns=ast.Subscript(
            ast.Name("Iterator", ast.Load()),
            copy.deepcopy(elem_type),
            ast.Load(),
        ),
    )
    ast.fix_missing_locations(ast.copy_location(fn_def, node))
    ctx.add_top_level(fn_def)
    return ast.Call(ast.Name(fn_name, ast.Load()), [source], [])


def _lower_iter_sentinel(node: ast.Call, ctx: Ctx) -> ast.AST:
    fn_expr, sentinel_expr = node.args
    known, local = _enclosing_context(ctx)
    fn_type = expr_type_of(fn_expr, known, local)
    sent_type = expr_type_of(sentinel_expr, known, local)
    elem_type = (
        _callable_return_type(fn_type) or sent_type or _target_iterator_elem(ctx)
    )
    if sent_type is None:
        sent_type = elem_type
    if elem_type is None or sent_type is None:
        ctx.error(node, "cannot infer iter(callable, sentinel) element type")
    ctx.ensure_import("collections.abc", "Callable")
    ctx.ensure_import("collections.abc", "Iterator")
    fn_name = ctx.new_name("iter_sent")
    call_name = ctx.new_name("fn")
    sent_name = ctx.new_name("sent")
    val_name = ctx.new_name("val")
    callable_ann = ast.Subscript(
        ast.Name("Callable", ast.Load()),
        ast.Tuple([ast.List([], ast.Load()), copy.deepcopy(elem_type)], ast.Load()),
        ast.Load(),
    )
    fn_def = ast.FunctionDef(
        name=fn_name,
        args=ast.arguments(
            [],
            [
                ast.arg(arg=call_name, annotation=callable_ann),
                ast.arg(arg=sent_name, annotation=copy.deepcopy(sent_type)),
            ],
            None,
            [],
            [],
            None,
            [],
        ),
        body=[
            ast.While(
                test=ast.Constant(True),
                body=[
                    ast.AnnAssign(
                        target=ast.Name(val_name, ast.Store()),
                        annotation=copy.deepcopy(elem_type),
                        value=ast.Call(ast.Name(call_name, ast.Load()), [], []),
                        simple=1,
                    ),
                    ast.If(
                        test=ast.Compare(
                            left=ast.Name(val_name, ast.Load()),
                            ops=[ast.Eq()],
                            comparators=[ast.Name(sent_name, ast.Load())],
                        ),
                        body=[ast.Break()],
                        orelse=[],
                    ),
                    ast.Expr(ast.Yield(ast.Name(val_name, ast.Load()))),
                ],
                orelse=[],
            )
        ],
        decorator_list=[],
        returns=ast.Subscript(
            ast.Name("Iterator", ast.Load()),
            copy.deepcopy(elem_type),
            ast.Load(),
        ),
    )
    ast.fix_missing_locations(ast.copy_location(fn_def, node))
    ctx.add_top_level(fn_def)
    return ast.Call(ast.Name(fn_name, ast.Load()), [fn_expr, sentinel_expr], [])


def lower_iter_builtin(node: ast.AST, ctx: Ctx) -> ast.AST:
    if not isinstance(node, ast.Call):
        return node
    if node.keywords:
        ctx.error(node, "iter() does not accept keyword arguments")
    if any(isinstance(arg, ast.Starred) for arg in node.args):
        ctx.error(node, "iter() does not accept starred arguments")
    if len(node.args) == 1:
        return _lower_iter_one(node, ctx)
    if len(node.args) == 2:
        return _lower_iter_sentinel(node, ctx)
    ctx.error(node, "iter() expects 1 or 2 arguments")
    return node
