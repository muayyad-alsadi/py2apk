"""Pass-2 processors migrated from ``rewrite_calls`` (``_PythonCalls``)."""

from __future__ import annotations

import ast
import copy
import math
from typing import TYPE_CHECKING

from Py2APK.compiler_j.comprehensions import _is_call_to, _listed, _Run
from Py2APK.compiler_j.generic import _is_empty_container
from Py2APK.compiler_j.infer import expr_type_of, iter_elem_type_of
from Py2APK.compiler_j.passes.closures import (
    _enclosing_context,
    _iter_param_type,
    _target_iterator_elem,
    is_type_of,
)
from Py2APK.compiler_j.passes.facts import eager_call_lambda

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes.registry import Ctx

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
    joined = _expand_starred_elts(node.elts)
    if isinstance(node, ast.List):
        return joined
    return ast.Call(ast.Name("tuple", ast.Load()), [joined], [])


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


def _has_raw_await(node: ast.AST) -> bool:
    if type(node) is ast.Await:
        return True
    if isinstance(
        node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    ):
        return False
    return any(_has_raw_await(child) for child in ast.iter_child_nodes(node))


def is_asyncio_to_thread(node: ast.AST, ctx: Ctx) -> bool:
    _ = ctx
    if not isinstance(node, ast.Call) or not node.args:
        return False
    if not _is_call_to(node, {"asyncio.to_thread"}):
        return False
    return not _has_raw_await(node)


def lower_asyncio_to_thread(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if not isinstance(node, ast.Call) or not node.args:
        return node
    inner = ast.Call(node.args[0], list(node.args[1:]), list(node.keywords))
    lam = eager_call_lambda(inner)
    func: ast.expr = (
        ast.Attribute(node.func.value, "_to_thread", ast.Load())
        if isinstance(node.func, ast.Attribute)
        else ast.Name("_to_thread", ast.Load())
    )
    return ast.fix_missing_locations(
        ast.copy_location(ast.Call(func, [lam], []), node)
    )


def _as_dict(value: ast.expr, ctx: Ctx) -> ast.expr:
    """Return a dict for ``value``, which can be a dict or a loop over pairs."""
    if isinstance(value, ast.GeneratorExp):
        elt = value.elt
        if isinstance(elt, ast.Tuple) and len(elt.elts) == 2:
            return ast.DictComp(elt.elts[0], elt.elts[1], value.generators)
        value = _listed(value)
    known, local = _enclosing_context(ctx)
    if is_type_of(expr_type_of(value, known, local), "dict"):
        return value
    if iter_elem_type_of(value, known, local) is None:
        return value
    names = [ctx.new_name("key"), ctx.new_name("value")]
    targets: list[ast.expr] = [ast.Name(name, ast.Store()) for name in names]
    loop = ast.comprehension(ast.Tuple(targets, ast.Store()), value, [], 0)
    key, item = (ast.Name(name, ast.Load()) for name in names)
    return ast.DictComp(key, item, [loop])


def _joined_dict(values: list[ast.expr], keywords: list[ast.keyword]) -> ast.Dict:
    """Return ``{**value, "name": item}`` for each value and each keyword."""
    keys: list[ast.expr | None] = [None for _ in values]
    keys.extend(
        None if item.arg is None else ast.Constant(item.arg) for item in keywords
    )
    return ast.Dict(keys, [*values, *(item.value for item in keywords)])


_SET_JOINS = {
    "union": "copy",
    "intersection": "copy",
    "difference": "copy",
    "update": "union",
    "difference_update": "union",
    "intersection_update": "intersection",
}
"""The methods of a set that accept any number of loops, and what they use."""


def is_many_loops(node: ast.AST, ctx: Ctx) -> bool:
    """Match ``d.update(b=2)`` and ``s.union(a, b)`` on a known dict or set."""
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return False
    if node.func.attr not in _SET_JOINS:
        return False
    if any(isinstance(item, ast.Starred) for item in node.args):
        return False
    if node.func.attr != "update" and len(node.args) == 1:
        return False
    known, local = _enclosing_context(ctx)
    kind = expr_type_of(node.func.value, known, local)
    if is_type_of(kind, "dict"):
        return node.func.attr == "update" and len(node.args) <= 1
    many = len(node.args) != 1 and not node.keywords
    return many and is_type_of(kind, "set", "frozenset")


def lower_many_loops(node: ast.AST, ctx: Ctx) -> ast.AST:
    """Return ``d.update({"b": 2})`` or ``s.union(a).union(b)``."""
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return node
    known, local = _enclosing_context(ctx)
    if is_type_of(expr_type_of(node.func.value, known, local), "dict"):
        made_dicts: list[ast.expr] = [_as_dict(value, ctx) for value in node.args]
        if node.keywords or not made_dicts:
            made_dicts = [_joined_dict(made_dicts, node.keywords)]
        elif made_dicts[0] is node.args[0]:
            return node
        return ast.Call(node.func, made_dicts, [])
    used = _SET_JOINS[node.func.attr]
    if used == "copy":
        name, made, rest = node.func.attr, node.func.value, node.args
    elif node.args:
        name, rest = used, node.args[1:]
        first = _listed(node.args[0])
        made = ast.SetComp(first.elt, first.generators)
    else:
        return ast.Call(
            ast.Attribute(node.func.value, "update", ast.Load()), [ast.List([], ast.Load())], []
        )
    for item in rest:
        made = ast.Call(ast.Attribute(made, name, ast.Load()), [item], [])
    if used != "copy":
        return ast.Call(node.func, [made], [])
    if not rest:
        return ast.Call(ast.Attribute(made, "copy", ast.Load()), [], [])
    return made


def is_empty_test(node: ast.AST, ctx: Ctx) -> bool:
    """Match ``len({})``, and ``x in {}`` when ``x`` does no work."""
    if isinstance(node, ast.Call):
        is_len = _is_call_to(node, {"len"}) and len(node.args) == 1
        if not is_len or node.keywords or _is_shadowed_in_ctx("len", ctx):
            return False
        item = node.args[0]
        no_items = isinstance(item, ast.Tuple) and not item.elts
        return no_items or _is_empty_container(item)
    return (
        isinstance(node, ast.Compare)
        and len(node.ops) == 1
        and isinstance(node.ops[0], ast.In | ast.NotIn)
        and isinstance(node.left, ast.Constant | ast.Name)
        and _is_empty_container(node.comparators[0])
    )


def lower_empty_test(node: ast.AST, ctx: Ctx) -> ast.AST:
    _ = ctx
    if isinstance(node, ast.Call):
        return ast.Constant(0)
    if not isinstance(node, ast.Compare):
        return node
    return ast.Constant(isinstance(node.ops[0], ast.NotIn))


def is_from_keys(node: ast.AST, ctx: Ctx) -> bool:
    return (
        isinstance(node, ast.Call)
        and _is_call_to(node, {"dict.fromkeys"})
        and 1 <= len(node.args) <= 2
        and not node.keywords
        and not any(isinstance(item, ast.Starred) for item in node.args)
        and not _is_shadowed_in_ctx("dict", ctx)
    )


def lower_from_keys(node: ast.AST, ctx: Ctx) -> ast.AST:
    """Return ``{key: value for key in keys}``. All keys share one ``value``."""
    if not isinstance(node, ast.Call):
        return node
    value = node.args[1] if len(node.args) == 2 else ast.Constant(None)
    name = ctx.new_name("key")
    loops = [ast.comprehension(ast.Name(name, ast.Store()), node.args[0], [], 0)]
    if not isinstance(value, ast.Constant | ast.Name):
        held = ctx.new_name("value")
        once = ast.List([value], ast.Load())
        loops.insert(0, ast.comprehension(ast.Name(held, ast.Store()), once, [], 0))
        value = ast.Name(held, ast.Load())
    return ast.DictComp(ast.Name(name, ast.Load()), value, loops)


def _extreme_by_key(node: ast.Call, name: str) -> ast.expr | None:
    """Return the first item of ``sorted`` for ``min`` and ``max`` with a key.

    ``sorted`` keeps the order of equal items, so the first one wins.
    """
    keys = [item for item in node.keywords if item.arg == "key"]
    defaults = [item for item in node.keywords if item.arg == "default"]
    if len(keys) + len(defaults) != len(node.keywords) or not node.args:
        return None
    values = node.args[0]
    if len(node.args) > 1:
        values = ast.List(node.args, ast.Load())
    elif isinstance(values, ast.GeneratorExp):
        values = _listed(values)
    back = ast.keyword("reverse", ast.Constant(name == "max"))
    ready = ast.Call(ast.Name("sorted", ast.Load()), [values], [*keys, back])
    if not defaults:
        return ast.Subscript(ready, ast.Constant(0), ast.Load())
    if len(node.args) > 1:
        return None
    first = ast.Subscript(ready, ast.Slice(None, ast.Constant(1), None), ast.Load())
    return ast.Call(node.func, [first], defaults)


def is_pow_call(node: ast.AST, ctx: Ctx) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "pow"
        and len(node.args) == 2
        and not node.keywords
        and not any(isinstance(item, ast.Starred) for item in node.args)
        and not _is_shadowed_in_ctx("pow", ctx)
    )


def lower_pow_call(node: ast.AST, ctx: Ctx) -> ast.AST:
    """Return ``a ** b`` for ``pow(a, b)``."""
    _ = ctx
    if not isinstance(node, ast.Call):
        return node
    return ast.BinOp(node.args[0], ast.Pow(), node.args[1])


def _made_container(node: ast.Call, ctx: Ctx) -> ast.expr | None:
    """Return the literal or the comprehension for ``list(x)`` and its relatives."""
    name = node.func.id if isinstance(node.func, ast.Name) else ""
    if name == "dict" and len(node.args) <= 1:
        made = [_as_dict(value, ctx) for value in node.args]
        if made and not node.keywords and isinstance(made[0], ast.DictComp):
            return made[0]
        return _joined_dict(made, node.keywords)
    if name in {"min", "max"} and any(item.arg == "key" for item in node.keywords):
        return _extreme_by_key(node, name)
    if node.keywords:
        return None
    if name == "list" and not node.args:
        return ast.List([], ast.Load())
    if name == "tuple" and not node.args:
        return ast.Tuple([], ast.Load())
    if name == "map" and len(node.args) == 2:
        called = _builtin_applied(node.args[0])
        if called is None:
            return None
        loop = ast.comprehension(ast.Name("_item", ast.Store()), node.args[1], [], 0)
        return ast.ListComp(called, [loop])
    if len(node.args) != 1:
        return None
    if name == "list":
        return _listed(node.args[0])
    if name == "tuple":
        if isinstance(node.args[0], ast.ListComp):
            return None
        return ast.Call(node.func, [_listed(node.args[0])], [])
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
    made = _made_container(node, ctx)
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
