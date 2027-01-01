"""Lightweight signature normalization and constant-folding helpers.

Runs before ``infer_types`` in both ``_read_tree`` and ``lower`` so the
indexer and the compiler observe the same folded default expressions without
running Pass 2 during indexing.
"""

from __future__ import annotations

import ast
from collections.abc import Mapping

from Py2APK.compiler_j.scopes import arg_names, function_names, scope_names, store_names

_UNFOLDABLE = object()
_ASYNCIO_COMPILER_NAMES = frozenset(
    {"to_thread", "create_task", "run", "ensure_future", "gather"}
)
_MAX_FOLD_SHIFT = 64
_MAX_FOLD_BITS = 1000
_MAX_FOLD_REPEAT = 10_000


def _mutated_module_names(tree: ast.Module) -> set[str]:
    """Return module-level names assigned more than once or declared ``global``."""
    assigned: set[str] = set()
    mutated: set[str] = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            if stmt.value is None:
                continue
            name = stmt.target.id
            if name in assigned:
                mutated.add(name)
            assigned.add(name)
            continue
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if not isinstance(target, ast.Name):
                    continue
                if target.id in assigned:
                    mutated.add(target.id)
                assigned.add(target.id)
            continue
        if isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
            mutated.add(stmt.target.id)
    for node in ast.walk(tree):
        if isinstance(node, ast.Global):
            mutated.update(node.names)
    return mutated


def _eval_unary(op: ast.unaryop, value: object) -> object:
    if isinstance(op, ast.Not):
        if isinstance(value, bool | int | float | str | bytes) or value is None:
            return not value
        return _UNFOLDABLE
    if isinstance(value, bool):
        return _UNFOLDABLE
    if isinstance(op, ast.USub) and isinstance(value, int | float):
        return -value
    if isinstance(op, ast.UAdd) and isinstance(value, int | float):
        return +value
    if isinstance(op, ast.Invert) and isinstance(value, int):
        return ~value
    return _UNFOLDABLE


def _eval_int_binop(op: ast.operator, left: int, right: int) -> object:
    if isinstance(op, ast.LShift):
        fits = 0 <= right <= _MAX_FOLD_BITS - left.bit_length()
        return left << right if fits else _UNFOLDABLE
    if isinstance(op, ast.RShift):
        return left >> right if 0 <= right <= _MAX_FOLD_SHIFT else _UNFOLDABLE
    if isinstance(op, ast.BitOr):
        return left | right
    if isinstance(op, ast.BitXor):
        return left ^ right
    if isinstance(op, ast.BitAnd):
        return left & right
    return _UNFOLDABLE


def _eval_power(left: int | float, right: int | float) -> object:
    if not isinstance(right, int) or right < 0:
        return _UNFOLDABLE
    if isinstance(left, int):
        small = left.bit_length() * right <= _MAX_FOLD_BITS
    else:
        small = right <= _MAX_FOLD_SHIFT
    return left**right if small else _UNFOLDABLE


def _eval_num_binop(
    op: ast.operator, left: int | float, right: int | float
) -> object:
    if isinstance(op, ast.Sub):
        return left - right
    if isinstance(op, ast.Div):
        return left / right if right != 0 else _UNFOLDABLE
    if isinstance(op, ast.FloorDiv):
        return left // right if right != 0 else _UNFOLDABLE
    if isinstance(op, ast.Mod):
        return left % right if right != 0 else _UNFOLDABLE
    if isinstance(op, ast.Pow):
        return _eval_power(left, right)
    if isinstance(left, int) and isinstance(right, int):
        return _eval_int_binop(op, left, right)
    return _UNFOLDABLE


def _eval_binop(op: ast.operator, left: object, right: object) -> object:
    if isinstance(left, bool) or isinstance(right, bool):
        return _UNFOLDABLE
    if isinstance(op, ast.Add):
        if isinstance(left, int | float) and isinstance(right, int | float):
            return left + right
        if isinstance(left, str) and isinstance(right, str):
            return left + right
        return _UNFOLDABLE
    if isinstance(op, ast.Mult):
        if isinstance(left, int | float) and isinstance(right, int | float):
            return left * right
        if isinstance(left, str) and isinstance(right, int):
            return left * right if 0 <= right <= _MAX_FOLD_REPEAT else _UNFOLDABLE
        if isinstance(left, int) and isinstance(right, str):
            return left * right if 0 <= left <= _MAX_FOLD_REPEAT else _UNFOLDABLE
        return _UNFOLDABLE
    if isinstance(left, int | float) and isinstance(right, int | float):
        return _eval_num_binop(op, left, right)
    return _UNFOLDABLE


def _eval_constant(
    expr: ast.expr, constants: Mapping[str, object] | None = None
) -> object:
    if isinstance(expr, ast.Constant):
        if (
            isinstance(expr.value, bool | int | float | str | bytes)
            or expr.value is None
        ):
            return expr.value
        return _UNFOLDABLE
    if isinstance(expr, ast.Name):
        if constants is not None and expr.id in constants:
            return constants[expr.id]
        return _UNFOLDABLE
    if isinstance(expr, ast.UnaryOp):
        operand = _eval_constant(expr.operand, constants)
        if operand is _UNFOLDABLE:
            return _UNFOLDABLE
        return _eval_unary(expr.op, operand)
    if isinstance(expr, ast.BinOp):
        left = _eval_constant(expr.left, constants)
        if left is _UNFOLDABLE:
            return _UNFOLDABLE
        right = _eval_constant(expr.right, constants)
        if right is _UNFOLDABLE:
            return _UNFOLDABLE
        return _eval_binop(expr.op, left, right)
    if isinstance(expr, ast.Tuple):
        items: list[object] = []
        for elt in expr.elts:
            folded = _eval_constant(elt, constants)
            if folded is _UNFOLDABLE:
                return _UNFOLDABLE
            items.append(folded)
        return tuple(items)
    return _UNFOLDABLE


def _value_to_ast(value: object, origin: ast.AST) -> ast.expr | None:
    if isinstance(value, bool | int | float | str | bytes) or value is None:
        return ast.copy_location(ast.Constant(value), origin)
    if isinstance(value, tuple):
        elts: list[ast.expr] = []
        for item in value:
            node = _value_to_ast(item, origin)
            if node is None:
                return None
            elts.append(node)
        return ast.copy_location(ast.Tuple(elts=elts, ctx=ast.Load()), origin)
    return None


def fold_constant_expr(
    expr: ast.expr, constants: Mapping[str, object] | None = None
) -> ast.expr | None:
    """Fold ``expr`` to a constant or tuple of constants, or return ``None``."""
    value = _eval_constant(expr, constants)
    if value is _UNFOLDABLE:
        return None
    return _value_to_ast(value, expr)


def collect_module_constants(tree: ast.Module) -> dict[str, object]:
    """Return module-level constant bindings from ``tree`` in source order."""
    mutated = _mutated_module_names(tree)
    constants: dict[str, object] = {}
    for stmt in tree.body:
        name: str | None = None
        value_expr: ast.expr | None = None
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            name = stmt.target.id
            value_expr = stmt.value
        elif (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
        ):
            name = stmt.targets[0].id
            value_expr = stmt.value
        if name is None or value_expr is None or name in mutated:
            continue
        evaluated = _eval_constant(value_expr, constants)
        if evaluated is _UNFOLDABLE or evaluated is None:
            continue
        constants[name] = evaluated
    return constants


def regular_parameters(
    args: ast.arguments, *, has_self: bool = False
) -> tuple[list[ast.arg], int, int]:
    """Return ``(regular_args, posonly_count, kwonly_count)`` in JVM order.

    Regular parameters are ordered ``posonly + args + kwonly``, excluding the
    leading ``self`` parameter when ``has_self`` is true.
    """
    posonly = list(args.posonlyargs)
    normal = list(args.args)
    if has_self:
        if posonly:
            posonly = posonly[1:]
        elif normal:
            normal = normal[1:]
    kwonly = list(args.kwonlyargs)
    return posonly + normal + kwonly, len(posonly), len(kwonly)


def all_parameters(
    args: ast.arguments, *, has_self: bool = False
) -> list[ast.arg]:
    """Return all JVM-visible parameters in canonical order.

    Order: ``posonly + args + kwonly + [vararg] + [kwarg]``, excluding the
    leading ``self`` parameter when ``has_self`` is true.
    """
    ordered, _, _ = regular_parameters(args, has_self=has_self)
    if args.vararg is not None:
        ordered.append(args.vararg)
    if args.kwarg is not None:
        ordered.append(args.kwarg)
    return ordered


def parameter_default_pairs(
    args: ast.arguments, *, has_self: bool = False
) -> tuple[list[tuple[ast.arg, ast.expr]], ast.expr | None]:
    """Return ``(pairs, self_default)`` for positional and keyword-only defaults.

    ``pairs`` maps each parameter with a default (excluding ``self``) to its
    default AST expression. If ``has_self`` is true and a default lands on the
    leading parameter, ``self_default`` is that default expression.
    """
    positional = args.posonlyargs + args.args
    raw_defaults = args.defaults
    count = min(len(positional), len(raw_defaults))
    start = len(positional) - count
    if has_self and count > 0 and start == 0:
        return [], raw_defaults[-count]
    pairs: list[tuple[ast.arg, ast.expr]] = []
    if count > 0:
        for argument, expr in zip(
            positional[start:], raw_defaults[-count:], strict=True
        ):
            pairs.append((argument, expr))
    for argument, expr in zip(args.kwonlyargs, args.kw_defaults, strict=True):
        if expr is not None:
            pairs.append((argument, expr))
    return pairs, None


def vararg_annotation(arg: ast.arg) -> ast.expr:
    """Return ``tuple[T, ...]`` for an annotated ``*args: T`` parameter."""
    if arg.annotation is None:
        raise ValueError(f"vararg {arg.arg!r} has no annotation")
    inner = ast.Tuple(
        elts=[arg.annotation, ast.Constant(Ellipsis)], ctx=ast.Load()
    )
    made = ast.Subscript(ast.Name("tuple", ast.Load()), inner, ast.Load())
    return ast.fix_missing_locations(ast.copy_location(made, arg))


def kwarg_annotation(arg: ast.arg) -> ast.expr:
    """Return ``dict[str, T]`` for an annotated ``**kwargs: T`` parameter."""
    if arg.annotation is None:
        raise ValueError(f"kwarg {arg.arg!r} has no annotation")
    inner = ast.Tuple(
        elts=[ast.Name("str", ast.Load()), arg.annotation], ctx=ast.Load()
    )
    made = ast.Subscript(ast.Name("dict", ast.Load()), inner, ast.Load())
    return ast.fix_missing_locations(ast.copy_location(made, arg))


def _fold_function_defaults(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    constants: Mapping[str, object],
) -> None:
    for index, expr in enumerate(node.args.defaults):
        folded = fold_constant_expr(expr, constants)
        if folded is not None:
            node.args.defaults[index] = folded
    for index, expr in enumerate(node.args.kw_defaults):
        if expr is None:
            continue
        folded = fold_constant_expr(expr, constants)
        if folded is not None:
            node.args.kw_defaults[index] = folded


class _FoldWidePowers(ast.NodeTransformer):
    """Replace int arithmetic on literals that has ``**`` or ``<<``.

    The JVM computes it in 32 bits, so ``2 ** 40`` gives 0 there. The type of
    the result, ``int`` or ``long``, comes from its value.
    """

    def _fold(self, node: ast.expr) -> ast.AST:
        parts = list(ast.walk(node))
        if any(
            isinstance(part, ast.BinOp) and isinstance(part.op, ast.Pow | ast.LShift)
            for part in parts
        ):
            value = _eval_constant(node)
            if isinstance(value, int) and not any(
                isinstance(part, ast.Constant) and not isinstance(part.value, int)
                for part in parts
            ):
                return ast.copy_location(ast.Constant(value), node)
        return self.generic_visit(node)

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        return self._fold(node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:
        return self._fold(node)


def _record_asyncio_import(
    stmt: ast.Import, module_aliases: set[str], direct_imports: dict[str, str]
) -> None:
    for alias in stmt.names:
        local = alias.asname or alias.name.split(".", 1)[0]
        module_aliases.discard(local)
        direct_imports.pop(local, None)
        if alias.name == "asyncio" and alias.asname and alias.asname != "asyncio":
            module_aliases.add(alias.asname)


def _record_asyncio_from(
    stmt: ast.ImportFrom, module_aliases: set[str], direct_imports: dict[str, str]
) -> None:
    is_asyncio = stmt.level == 0 and stmt.module == "asyncio"
    for alias in stmt.names:
        local = alias.asname or alias.name
        module_aliases.discard(local)
        direct_imports.pop(local, None)
        if is_asyncio and alias.name in _ASYNCIO_COMPILER_NAMES:
            direct_imports[local] = alias.name


def _collect_asyncio_bindings(
    tree: ast.Module,
) -> tuple[set[str], dict[str, str]]:
    """Collect unshadowed module-level ``asyncio`` aliases and compiler imports."""
    module_aliases: set[str] = set()
    direct_imports: dict[str, str] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Import):
            _record_asyncio_import(stmt, module_aliases, direct_imports)
        elif isinstance(stmt, ast.ImportFrom):
            _record_asyncio_from(stmt, module_aliases, direct_imports)
        else:
            for name in scope_names([stmt]).bound:
                module_aliases.discard(name)
                direct_imports.pop(name, None)
    return module_aliases, direct_imports


class _ScopedNormalizer(ast.NodeTransformer):
    """Base transformer tracking locally shadowed names without Pass-2 Ctx."""

    def __init__(self, initial_shadowed: frozenset[str] = frozenset()) -> None:
        self.shadowed: frozenset[str] = initial_shadowed

    def _visit_func(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> ast.AST:
        node.decorator_list = [self.visit(d) for d in node.decorator_list]
        node.args.defaults = [self.visit(d) for d in node.args.defaults]
        node.args.kw_defaults = [
            None if d is None else self.visit(d) for d in node.args.kw_defaults
        ]
        prev = self.shadowed
        self.shadowed = prev | function_names(node).locals
        try:
            node.body = [self.visit(s) for s in node.body]
        finally:
            self.shadowed = prev
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        return self._visit_func(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return self._visit_func(node)

    def visit_Lambda(self, node: ast.Lambda) -> ast.AST:
        node.args.defaults = [self.visit(d) for d in node.args.defaults]
        node.args.kw_defaults = [
            None if d is None else self.visit(d) for d in node.args.kw_defaults
        ]
        prev = self.shadowed
        self.shadowed = prev.union(arg_names(node.args))
        try:
            node.body = self.visit(node.body)
        finally:
            self.shadowed = prev
        return node

    def _visit_comp(
        self,
        node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
    ) -> ast.AST:
        prev = self.shadowed
        extra: set[str] = set()
        try:
            for gen in node.generators:
                gen.iter = self.visit(gen.iter)
                extra.update(store_names(gen.target))
                self.shadowed = prev | extra
                gen.ifs = [self.visit(test) for test in gen.ifs]
            if isinstance(node, ast.DictComp):
                node.key = self.visit(node.key)
                node.value = self.visit(node.value)
            else:
                node.elt = self.visit(node.elt)
        finally:
            self.shadowed = prev
        return node

    def visit_ListComp(self, node: ast.ListComp) -> ast.AST:
        return self._visit_comp(node)

    def visit_SetComp(self, node: ast.SetComp) -> ast.AST:
        return self._visit_comp(node)

    def visit_DictComp(self, node: ast.DictComp) -> ast.AST:
        return self._visit_comp(node)

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> ast.AST:
        return self._visit_comp(node)


class _AsyncioNormalizer(_ScopedNormalizer):
    """Rewrite unshadowed ``from asyncio import`` / ``import asyncio as`` calls."""

    def __init__(
        self, module_aliases: set[str], direct_imports: dict[str, str]
    ) -> None:
        super().__init__()
        self.module_aliases = module_aliases
        self.direct_imports = direct_imports
        self.used_asyncio = False

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        func = node.func
        if isinstance(func, ast.Name) and func.id not in self.shadowed:
            target = self.direct_imports.get(func.id)
            if target is not None:
                node.func = ast.fix_missing_locations(
                    ast.copy_location(
                        ast.Attribute(
                            ast.Name("asyncio", ast.Load()), target, ast.Load()
                        ),
                        func,
                    )
                )
                self.used_asyncio = True
        elif (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Name)
            and func.value.id in self.module_aliases
            and func.value.id not in self.shadowed
            and func.attr in _ASYNCIO_COMPILER_NAMES
        ):
            func.value = ast.copy_location(
                ast.Name("asyncio", ast.Load()), func.value
            )
            self.used_asyncio = True
        return node


def _ensure_asyncio_import(tree: ast.Module) -> None:
    """Insert ``import asyncio`` after ``__future__`` imports if absent."""
    for stmt in tree.body:
        if isinstance(stmt, ast.Import) and any(
            a.name == "asyncio" and a.asname is None for a in stmt.names
        ):
            return
    insert_at = 0
    while insert_at < len(tree.body):
        stmt = tree.body[insert_at]
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":
            insert_at += 1
            continue
        break
    imp = ast.fix_missing_locations(
        ast.Import(names=[ast.alias(name="asyncio", asname=None)])
    )
    tree.body.insert(insert_at, imp)


def _normalize_asyncio_imports(tree: ast.Module) -> None:
    module_aliases, direct_imports = _collect_asyncio_bindings(tree)
    if not module_aliases and not direct_imports:
        return
    norm = _AsyncioNormalizer(module_aliases, direct_imports)
    _ = norm.visit(tree)
    if norm.used_asyncio:
        _ensure_asyncio_import(tree)


def _opt_slice_bound(expr: ast.expr) -> ast.expr | None:
    if isinstance(expr, ast.Constant) and expr.value is None:
        return None
    return expr


def _build_inline_slice(call: ast.Call) -> ast.Slice | None:
    if call.keywords or any(isinstance(arg, ast.Starred) for arg in call.args):
        return None
    count = len(call.args)
    if count == 1:
        made = ast.Slice(None, _opt_slice_bound(call.args[0]), None)
    elif count == 2:
        made = ast.Slice(
            _opt_slice_bound(call.args[0]), _opt_slice_bound(call.args[1]), None
        )
    elif count == 3:
        made = ast.Slice(
            _opt_slice_bound(call.args[0]),
            _opt_slice_bound(call.args[1]),
            _opt_slice_bound(call.args[2]),
        )
    else:
        return None
    return ast.copy_location(made, call)


class _InlineSliceNormalizer(_ScopedNormalizer):
    """Rewrite unshadowed ``xs[slice(...)]`` subscripts to ``ast.Slice``."""

    def visit_Subscript(self, node: ast.Subscript) -> ast.AST:
        node.value = self.visit(node.value)
        sub = node.slice
        if (
            isinstance(sub, ast.Call)
            and isinstance(sub.func, ast.Name)
            and sub.func.id == "slice"
            and "slice" not in self.shadowed
        ):
            sub.args = [self.visit(arg) for arg in sub.args]
            rebuilt = _build_inline_slice(sub)
            if rebuilt is not None:
                node.slice = rebuilt
                return ast.fix_missing_locations(node)
        node.slice = self.visit(sub)
        return node


def _normalize_inline_slices(tree: ast.Module) -> None:
    has_slice_sub = any(
        isinstance(n, ast.Subscript)
        and isinstance(n.slice, ast.Call)
        and isinstance(n.slice.func, ast.Name)
        and n.slice.func.id == "slice"
        for n in ast.walk(tree)
    )
    if not has_slice_sub:
        return
    mod_bound = frozenset(scope_names(tree.body).bound)
    _ = _InlineSliceNormalizer(mod_bound).visit(tree)


def normalize_signatures(tree: ast.Module) -> ast.Module:
    """Normalize literal powers, asyncio imports, inline slices, and defaults.

    Folds literal ``**`` and ``<<``, canonicalizes unshadowed ``asyncio``
    imports/aliases, rewrites unshadowed ``xs[slice(...)]`` to ``ast.Slice``,
    and folds constant default expressions in place.
    Idempotent and safe to run in ``_read_tree`` without Pass 2.
    """
    _normalize_asyncio_imports(tree)
    _normalize_inline_slices(tree)
    _ = _FoldWidePowers().visit(tree)
    constants = collect_module_constants(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            _fold_function_defaults(node, constants)
    return tree
