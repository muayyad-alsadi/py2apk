"""Lower ``await`` inside ``async def`` to statement-level ``_Suspend`` nodes.

Each ``await`` inside an ``async def`` (including async generators) is lifted
into statement position as ``_Suspend(expr)`` while preserving Python's
left-to-right evaluation order, short-circuiting for ``and``/``or``/ternary/
chained comparisons, and ``while ... else`` semantics. Nested function,
class, and lambda scopes are left untouched (pass 2 visits children first,
so nested ``async def`` bodies are lowered in their own pass).

Other code can run during an ``await``. So ``_freeze`` saves each value on the
left of an ``await`` in a new local. A value that nothing can change stays in
its place: a constant, a class, a lambda, an empty list, or a local that no
other code binds. Some of these also lose their type in a local.
"""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NoReturn, TypeVar

from Py2APK.compiler_j.comprehensions import _is_call_to
from Py2APK.compiler_j.infer import _looks_like_class, expr_type_of
from Py2APK.compiler_j.passes.calls import lower_asyncio_to_thread
from Py2APK.compiler_j.passes.closures import (
    _arg_names,
    _enclosing_context,
    _store_names_in,
)
from Py2APK.compiler_j.types import _ExitTrue, _Suspend

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes.registry import Ctx

_T = TypeVar("_T", bound=ast.AST)
_FnNode = ast.FunctionDef | ast.AsyncFunctionDef
_Lowered = tuple[list[ast.stmt], ast.expr]
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_CONTAINERS = frozenset(
    {
        "Counter",
        "OrderedDict",
        "defaultdict",
        "deque",
        "dict",
        "frozenset",
        "list",
        "set",
        "tuple",
    }
)
_SCALARS = frozenset(
    {"None", "bool", "bytes", "double", "float", "int", "long", "str"}
)


@dataclass
class _Names:
    """The names that one function binds in its own scope."""

    stored: set[str] = field(default_factory=set)
    walrus: set[str] = field(default_factory=set)
    defined: set[str] = field(default_factory=set)
    outer: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class _Scope:
    """What the pass knows about the names of one ``async def``."""

    ctx: Ctx
    node: ast.AsyncFunctionDef
    variables: frozenset[str]
    """Parameters and locals, also of the functions around this one."""
    volatile: frozenset[str]
    """Variables that can get a new value in the middle of an expression."""
    rebound: frozenset[str]
    """Volatile variables that ``nonlocal`` or ``:=`` binds.

    Only these are safe to copy before a method changes the list in place. The
    closure pass puts them in a box, so the copy is the same list.
    """
    methods: frozenset[str]
    """Methods of the class around this function. ``self.m`` has no value type."""

    def new_name(self, prefix: str) -> str:
        return self.ctx.new_name(prefix)

    def error(self, node: ast.AST, msg: str) -> NoReturn:
        self.ctx.error(node, msg)


def _loc(node: _T, origin: ast.AST) -> _T:
    return ast.fix_missing_locations(ast.copy_location(node, origin))


def _load(name: str, origin: ast.AST) -> ast.Name:
    return _loc(ast.Name(name, ast.Load()), origin)


def _set_name(name: str, value: ast.expr, origin: ast.AST) -> ast.Assign:
    return _loc(ast.Assign([ast.Name(name, ast.Store())], value), origin)


def _negated(test: ast.expr, origin: ast.AST) -> ast.expr:
    return _loc(ast.UnaryOp(ast.Not(), test), origin)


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


# --- Names -----------------------------------------------------------------


def _names_of(node: _FnNode) -> _Names:
    """Collect the names of ``node``. Comprehension targets are not among them."""
    names = _Names(stored=set(_arg_names(node.args)))
    pending: list[ast.AST] = list(node.body)
    while pending:
        item = pending.pop()
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.defined.add(item.name)
            continue
        if isinstance(item, ast.Lambda):
            continue
        if isinstance(item, (ast.Import, ast.ImportFrom)):
            names.defined.update(a.asname or a.name.split(".")[0] for a in item.names)
            continue
        if isinstance(item, ast.comprehension):
            pending.extend((item.iter, *item.ifs))
            continue
        if isinstance(item, (ast.Nonlocal, ast.Global)):
            names.outer.update(item.names)
        elif isinstance(item, ast.NamedExpr):
            names.walrus.add(item.target.id)
        elif isinstance(item, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)):
            if item.name is not None:
                names.stored.add(item.name)
        elif isinstance(item, ast.Name) and not isinstance(item.ctx, ast.Load):
            names.stored.add(item.id)
        pending.extend(ast.iter_child_nodes(item))
    names.stored -= names.outer
    return names


def _nonlocal_names(node: ast.AST) -> set[str]:
    return {
        name
        for item in ast.walk(node)
        if isinstance(item, ast.Nonlocal)
        for name in item.names
    }


def _method_names(ctx: Ctx) -> frozenset[str]:
    """Return the methods of the enclosing class and of its bases in the module."""
    if ctx.enclosing_class is None:
        return frozenset()
    body = ctx.module.body if ctx.module is not None else []
    classes = {item.name: item for item in body if isinstance(item, ast.ClassDef)}
    found: set[str] = set()
    seen: set[str] = set()
    pending = [ctx.enclosing_class]
    while pending:
        cls = pending.pop()
        if cls.name in seen:
            continue
        seen.add(cls.name)
        found.update(_defs_in(cls))
        pending.extend(
            classes[base.id]
            for base in cls.bases
            if isinstance(base, ast.Name) and base.id in classes
        )
    return frozenset(found)


def _defs_in(cls: ast.ClassDef) -> set[str]:
    """Return the methods of ``cls``. A property is a value, not a method."""
    return {
        item.name
        for item in cls.body
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
        and all(
            isinstance(mark, ast.Name) and mark.id in {"staticmethod", "classmethod"}
            for mark in item.decorator_list
        )
    }


def _scope_of(node: ast.AsyncFunctionDef, ctx: Ctx) -> _Scope:
    own = _names_of(node)
    variables: set[str] = set()
    outer_stored: set[str] = set()
    for fn in ctx.func_stack:
        names = _names_of(fn)
        variables -= names.defined
        outer_stored -= names.defined
        variables |= names.stored
        params = set(_arg_names(fn.args))
        outer_stored = (outer_stored - params) | (names.stored - params)
    free = variables - own.stored - own.defined
    inside = _nonlocal_names(node)
    around = _nonlocal_names(ctx.func_stack[0]) if ctx.func_stack else set()
    rebound = own.walrus | (own.stored & inside) | (free & (around | inside))
    return _Scope(
        ctx=ctx,
        node=node,
        variables=frozenset(free | own.stored),
        volatile=frozenset(rebound | (free & outer_stored)),
        rebound=frozenset(rebound),
        methods=_method_names(ctx),
    )


def _rename(node: ast.AST, names: dict[str, str]) -> None:
    """Rename variables in place. An inner scope can hide a name."""
    if not names:
        return
    if isinstance(node, ast.Name):
        node.id = names.get(node.id, node.id)
        return
    if isinstance(node, ast.Lambda):
        for default in (*node.args.defaults, *node.args.kw_defaults):
            if default is not None:
                _rename(default, names)
        hidden = set(_arg_names(node.args))
        _rename(node.body, {k: v for k, v in names.items() if k not in hidden})
        return
    if not isinstance(node, _COMPREHENSIONS):
        for child in ast.iter_child_nodes(node):
            _rename(child, names)
        return
    first = node.generators[0]
    _rename(first.iter, names)
    hidden = {name for gen in node.generators for name in _store_names_in(gen.target)}
    inner = {k: v for k, v in names.items() if k not in hidden}
    for gen in node.generators:
        _rename(gen.target, inner)
        if gen is not first:
            _rename(gen.iter, inner)
        for test in gen.ifs:
            _rename(test, inner)
    parts = (
        (node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,)
    )
    for part in parts:
        _rename(part, inner)


# --- Values that must be saved before an await -----------------------------


def _dotted(node: ast.Attribute) -> tuple[str, list[str]] | None:
    """Return ``("a", ["b", "c"])`` for ``a.b.c``."""
    attrs: list[str] = []
    cur: ast.expr = node
    while isinstance(cur, ast.Attribute):
        attrs.append(cur.attr)
        cur = cur.value
    return (cur.id, attrs[::-1]) if isinstance(cur, ast.Name) else None


def _is_static_path(node: ast.Attribute, scope: _Scope) -> bool:
    """Return whether ``node`` names a module, a class, or one of their functions.

    Such a name has no value that a local can hold, and it does not change.
    """
    path = _dotted(node)
    if path is None or path[0] in scope.variables:
        return False
    root, attrs = path
    if _looks_like_class(attrs[-1]):
        return True
    module = scope.ctx.module
    if module is None:
        return False
    imported = False
    for item in ast.walk(module):
        if isinstance(item, ast.Import):
            for alias in item.names:
                if (alias.asname or alias.name.split(".")[0]) != root:
                    continue
                imported = True
                dots = 0 if alias.asname else alias.name.count(".")
                if len(attrs) <= dots + 1:
                    return True
        elif isinstance(item, ast.ImportFrom):
            imported = imported or any((a.asname or a.name) == root for a in item.names)
    if imported:
        return False
    for stmt in module.body:
        if isinstance(stmt, ast.ClassDef) and stmt.name == root:
            return len(attrs) == 1 and attrs[0] in _defs_in(stmt)
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            if any(root in _store_names_in(target) for target in targets):
                return False
    return True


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


def _stays_call(node: ast.Call, scope: _Scope) -> bool:
    """Return whether ``node`` is ``super()``, or a new container of fixed values."""
    if _is_cast_call(node):
        return _stays(node.args[1], scope)
    func = node.func
    if not isinstance(func, ast.Name) or func.id in scope.variables:
        return False
    if func.id == "super":
        return True
    if func.id not in _CONTAINERS or node.keywords:
        return False
    # ``list(xs)`` copies the items of ``xs`` now. ``defaultdict(list)`` does not.
    return all(
        arg.id in _CONTAINERS or arg.id in _SCALARS
        if isinstance(arg, ast.Name)
        else _stays(arg, scope)
        for arg in node.args
    )


def _stays(node: ast.expr, scope: _Scope) -> bool:
    """Return whether ``node`` gives the same value after a later ``await``."""
    if isinstance(node, (ast.Constant, ast.Lambda)):
        return True
    if isinstance(node, ast.Name):
        return node.id not in scope.volatile
    if isinstance(node, ast.UnaryOp):
        return isinstance(node.operand, ast.Constant)
    if isinstance(node, ast.JoinedStr):
        return all(isinstance(part, ast.Constant) for part in node.values)
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return all(_stays(item, scope) for item in node.elts)
    if isinstance(node, ast.Dict):
        return all(
            key is not None and _stays(key, scope) and _stays(value, scope)
            for key, value in zip(node.keys, node.values, strict=True)
        )
    if isinstance(node, ast.Call):
        return _stays_call(node, scope)
    if not isinstance(node, ast.Attribute):
        return False
    is_self = isinstance(node.value, ast.Name) and node.value.id == "self"
    if is_self and node.attr in scope.methods:
        return _stays(node.value, scope)
    return _is_static_path(node, scope)


def _bind_temp(
    expr: ast.expr,
    scope: _Scope,
    pre: list[ast.stmt],
    prefix: str,
) -> ast.Name:
    name = scope.new_name(prefix)
    pre.append(_set_name(name, expr, expr))
    return _load(name, expr)


def _freeze(expr: ast.expr, scope: _Scope, pre: list[ast.stmt]) -> ast.expr:
    """Save the value of ``expr`` now, so that a later ``await`` cannot change it.

    A list, tuple, set, or dict display stays in its place, where the code
    around it gives its type. Only its items are saved.
    """
    if _stays(expr, scope):
        return expr
    if isinstance(expr, ast.Starred):
        return _loc(ast.Starred(_freeze(expr.value, scope, pre), expr.ctx), expr)
    if isinstance(expr, ast.GeneratorExp):
        # Python also evaluates only the first iterable now.
        first = expr.generators[0]
        first.iter = _freeze(first.iter, scope, pre)
        return expr
    if isinstance(expr, (ast.List, ast.Tuple, ast.Set)) and not any(
        isinstance(item, ast.Starred) for item in expr.elts
    ):
        expr.elts = [_freeze(item, scope, pre) for item in expr.elts]
        return expr
    if isinstance(expr, ast.Dict) and None not in expr.keys:
        keys: list[ast.expr | None] = []
        values: list[ast.expr] = []
        for key, value in zip(expr.keys, expr.values, strict=True):
            keys.append(None if key is None else _freeze(key, scope, pre))
            values.append(_freeze(value, scope, pre))
        return _loc(ast.Dict(keys, values), expr)
    return _bind_temp(expr, scope, pre, "ev")


def _lower_seq(
    items: list[ast.expr],
    scope: _Scope,
    *,
    hold: bool = False,
) -> tuple[list[ast.stmt], list[ast.expr]]:
    """Lower expressions left to right. Save each value before a later ``await``.

    With ``hold``, an ``await`` comes after the last item too.
    """
    last_aw = len(items) if hold else -1
    if not hold:
        for idx, item in enumerate(items):
            if _has_await_in_node(item):
                last_aw = idx
    pre: list[ast.stmt] = []
    out: list[ast.expr] = []
    for idx, item in enumerate(items):
        if idx > last_aw:
            out.append(item)
            continue
        sub_pre, lowered = _lower_expr(item, scope)
        pre.extend(sub_pre)
        if idx < last_aw:
            lowered = _freeze(lowered, scope, pre)
        out.append(lowered)
    return (pre, out)


# --- Conditions ------------------------------------------------------------


def _lower_cond(test: ast.expr, scope: _Scope) -> _Lowered:
    """Lower ``test`` where only its truth matters.

    ``and`` and ``or`` become branches that set a ``bool``. So their sides can
    have different types.
    """
    if not _has_await_in_node(test):
        return ([], test)
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        pre, operand = _lower_cond(test.operand, scope)
        return (pre, _negated(operand, test))
    if isinstance(test, _ExitTrue) and type(test.value) is ast.Await:
        aw = test.value
        pre, inner = _lower_expr(aw.value, scope)
        return (pre, _loc(_ExitTrue(value=_suspend(inner, aw)), test))
    if not isinstance(test, ast.BoolOp):
        return _lower_expr(test, scope)
    pre, first = _lower_cond(test.values[0], scope)
    if not any(_has_await_in_node(value) for value in test.values[1:]):
        return (pre, _loc(ast.BoolOp(test.op, [first, *test.values[1:]]), test))
    is_and = isinstance(test.op, ast.And)
    name = scope.new_name("cond")
    links = [(pre, first), *(_lower_cond(value, scope) for value in test.values[1:])]
    body: list[ast.stmt] = [_set_name(name, ast.Constant(is_and), test)]
    for link_pre, link in reversed(links):
        check = link if is_and else _negated(link, link)
        body = [*link_pre, _loc(ast.If(check, body, []), link)]
    init = _set_name(name, ast.Constant(not is_and), test)
    return ([init, *body], _load(name, test))


def _lower_if(
    test: ast.expr,
    body: list[ast.stmt],
    orelse: list[ast.stmt],
    origin: ast.AST,
    scope: _Scope,
) -> list[ast.stmt]:
    """Return an ``if`` whose ``body`` and ``orelse`` are already lowered."""
    if (
        isinstance(test, ast.BoolOp)
        and isinstance(test.op, ast.And)
        and not orelse
        and any(_has_await_in_node(value) for value in test.values[1:])
    ):
        for value in reversed(test.values):
            pre, check = _lower_cond(value, scope)
            body = [*pre, _loc(ast.If(check, body, []), origin)]
        return body
    pre, check = _lower_cond(test, scope)
    return [*pre, _loc(ast.If(check, body, orelse), origin)]


def _lower_boolop(node: ast.BoolOp, scope: _Scope) -> _Lowered:
    pre0, v0 = _lower_expr(node.values[0], scope)
    if not any(_has_await_in_node(v) for v in node.values[1:]):
        return (pre0, _loc(ast.BoolOp(node.op, [v0, *node.values[1:]]), node))
    tmp = scope.new_name("bool")
    is_and = isinstance(node.op, ast.And)
    tail: list[ast.stmt] = []
    for value in reversed(node.values[1:]):
        sub_pre, lowered = _lower_expr(value, scope)
        cond: ast.expr = _load(tmp, value)
        if not is_and:
            cond = _negated(cond, value)
        body = [*sub_pre, _set_name(tmp, lowered, value), *tail]
        tail = [_loc(ast.If(cond, body, []), value)]
    return ([*pre0, _set_name(tmp, v0, node.values[0]), *tail], _load(tmp, node))


def _lower_ifexp(node: ast.IfExp, scope: _Scope) -> _Lowered:
    pre_t, test = _lower_cond(node.test, scope)
    if not _has_await_in_node(node.body) and not _has_await_in_node(node.orelse):
        return (pre_t, _loc(ast.IfExp(test, node.body, node.orelse), node))
    tmp = scope.new_name("ifexp")
    pre_b, body_val = _lower_expr(node.body, scope)
    pre_o, orelse_val = _lower_expr(node.orelse, scope)
    branch = ast.If(
        test,
        [*pre_b, _set_name(tmp, body_val, node.body)],
        [*pre_o, _set_name(tmp, orelse_val, node.orelse)],
    )
    return ([*pre_t, _loc(branch, node)], _load(tmp, node))


def _lower_compare(node: ast.Compare, scope: _Scope) -> _Lowered:
    if not any(_has_await_in_node(c) for c in node.comparators[1:]):
        pre, pair = _lower_seq([node.left, node.comparators[0]], scope)
        rest = [pair[1], *node.comparators[1:]]
        return (pre, _loc(ast.Compare(pair[0], node.ops, rest), node))
    pre, left = _lower_expr(node.left, scope)
    left = _freeze(left, scope, pre)
    res = scope.new_name("cmpres")
    links: list[list[ast.stmt]] = []
    last = len(node.ops) - 1
    for idx, (op, comp) in enumerate(zip(node.ops, node.comparators, strict=True)):
        link, right = _lower_expr(comp, scope)
        if idx < last:
            right = _bind_temp(right, scope, link, "cmp")
        link.append(_set_name(res, ast.Compare(left, [op], [right]), comp))
        links.append(link)
        left = copy.deepcopy(right)
    tail = links[-1]
    for idx in range(last - 1, -1, -1):
        comp = node.comparators[idx]
        tail = [*links[idx], _loc(ast.If(_load(res, comp), tail, []), comp)]
    return ([*pre, *tail], _load(res, node))


# --- Comprehensions --------------------------------------------------------


def _awaits_first_iter_only(node: ast.expr) -> bool:
    """Return whether only the first iterable has an ``await``.

    Python evaluates it one time, in the scope around the comprehension.
    """
    if not isinstance(node, _COMPREHENSIONS):
        return False
    if any(gen.is_async for gen in node.generators):
        return False
    first = node.generators[0]
    return not any(
        _has_await_in_node(part)
        for item in ast.iter_child_nodes(node)
        for part in (
            ast.iter_child_nodes(item) if isinstance(item, ast.comprehension) else [item]
        )
        if part is not first.iter
    )


def _comprehension_item(
    node: ast.ListComp | ast.SetComp | ast.DictComp, out: str, scope: _Scope
) -> list[ast.stmt]:
    """Return the statements that add one item to ``out``."""
    if isinstance(node, ast.DictComp):
        pre, key = _lower_expr(node.key, scope)
        key = _freeze(key, scope, pre)
        pre_v, value = _lower_expr(node.value, scope)
        place = ast.Subscript(ast.Name(out, ast.Load()), key, ast.Store())
        return [*pre, *pre_v, _loc(ast.Assign([place], value), node.key)]
    pre, value = _lower_expr(node.elt, scope)
    method = "append" if isinstance(node, ast.ListComp) else "add"
    call = ast.Call(
        ast.Attribute(ast.Name(out, ast.Load()), method, ast.Load()), [value], []
    )
    return [*pre, _loc(ast.Expr(call), node.elt)]


def _lower_comprehension(
    node: ast.ListComp | ast.SetComp | ast.DictComp, scope: _Scope
) -> _Lowered:
    """Lower to loops. The targets get new names, so no outer name changes."""
    first = node.generators[0]
    pre, first_iter = _lower_expr(first.iter, scope)
    names = {
        name: scope.new_name(name.lstrip("$"))
        for gen in node.generators
        for name in sorted(_store_names_in(gen.target))
    }
    first.iter = ast.Constant(None)
    for child in ast.iter_child_nodes(node):
        _rename(child, names)
    out = scope.new_name("comp")
    empty: ast.expr
    if isinstance(node, ast.ListComp):
        empty = ast.List([], ast.Load())
    elif isinstance(node, ast.SetComp):
        empty = ast.Call(ast.Name("set", ast.Load()), [], [])
    else:
        empty = ast.Dict([], [])
    body = _comprehension_item(node, out, scope)
    for gen in reversed(node.generators):
        for test in reversed(gen.ifs):
            body = _lower_if(test, body, [], test, scope)
        iter_pre: list[ast.stmt] = []
        source = first_iter
        if gen is not first:
            iter_pre, source = _lower_expr(gen.iter, scope)
        cls = ast.AsyncFor if gen.is_async else ast.For
        body = [*iter_pre, _loc(cls(gen.target, source, body, []), source)]
    return ([*pre, _set_name(out, empty, node), *body], _load(out, node))


# --- Other expressions -----------------------------------------------------


def _lower_call(node: ast.Call, scope: _Scope) -> _Lowered:
    if _is_cast_call(node):
        pre, val = _lower_expr(node.args[1], scope)
        return (pre, _loc(ast.Call(node.func, [node.args[0], val], []), node))
    func = node.func
    values = [arg.value if isinstance(arg, ast.Starred) else arg for arg in node.args]
    values.extend(kw.value for kw in node.keywords)
    # The first argument of ``to_thread`` is a function. ``box.run`` has no value
    # type, so save only ``box``.
    in_thread = _is_call_to(node, {"asyncio.to_thread"}) and bool(node.args)
    method = values[0] if in_thread else None
    if isinstance(method, ast.Attribute):
        values[0] = method.value
    head: ast.expr | None = None
    if isinstance(func, ast.Attribute):
        head = func.value
    elif not isinstance(func, ast.Name):
        head = func
    if isinstance(head, ast.Name) and head.id not in scope.rebound:
        head = None
    pre, lowered = _lower_seq(values if head is None else [head, *values], scope)
    if head is not None:
        head = lowered.pop(0)
        func = (
            _loc(ast.Attribute(head, func.attr, ast.Load()), func)
            if isinstance(func, ast.Attribute)
            else head
        )
    if isinstance(method, ast.Attribute):
        lowered[0] = _loc(ast.Attribute(lowered[0], method.attr, ast.Load()), method)
    args = [
        _loc(ast.Starred(val, ast.Load()), arg) if isinstance(arg, ast.Starred) else val
        for arg, val in zip(node.args, lowered, strict=False)
    ]
    keywords = [
        _loc(ast.keyword(kw.arg, val), kw)
        for kw, val in zip(node.keywords, lowered[len(args) :], strict=True)
    ]
    rebuilt = _loc(ast.Call(func, args, keywords), node)
    if not in_thread:
        return (pre, rebuilt)
    made = lower_asyncio_to_thread(rebuilt, scope.ctx)
    return (pre, made if isinstance(made, ast.expr) else rebuilt)


def _lower_slice(
    node: ast.Slice, scope: _Scope, *, hold: bool = False
) -> tuple[list[ast.stmt], ast.Slice]:
    parts = (node.lower, node.upper, node.step)
    pre, lowered = _lower_seq([p for p in parts if p is not None], scope, hold=hold)
    rest = iter(lowered)
    lower, upper, step = (None if part is None else next(rest) for part in parts)
    return (pre, _loc(ast.Slice(lower, upper, step), node))


def _lower_subscript(
    expr: ast.Subscript, scope: _Scope, *, hold: bool = False
) -> tuple[list[ast.stmt], ast.Subscript]:
    """Lower ``value[index]``. With ``hold``, an ``await`` comes after it."""
    pre, value = _lower_expr(expr.value, scope)
    is_store = not isinstance(expr.ctx, ast.Load)
    keeps = isinstance(value, ast.Name) and is_store and value.id not in scope.rebound
    if (hold or _has_await_in_node(expr.slice)) and not keeps:
        value = _freeze(value, scope, pre)
    index: ast.expr
    if isinstance(expr.slice, ast.Slice):
        pre_i, index = _lower_slice(expr.slice, scope, hold=hold)
    else:
        pre_i, items = _lower_seq([expr.slice], scope, hold=hold)
        index = items[0]
    return ([*pre, *pre_i], _loc(ast.Subscript(value, index, expr.ctx), expr))


def _lower_dict(node: ast.Dict, scope: _Scope) -> _Lowered:
    pairs = list(zip(node.keys, node.values, strict=True))
    last = max(
        idx
        for idx, pair in enumerate(pairs)
        if any(part is not None and _has_await_in_node(part) for part in pair)
    )
    pre: list[ast.stmt] = []
    keys: list[ast.expr | None] = []
    values: list[ast.expr] = []
    for idx, (key, value) in enumerate(pairs):
        if idx > last:
            keys.append(key)
            values.append(value)
            continue
        parts = [value] if key is None else [key, value]
        sub_pre, lowered = _lower_seq(parts, scope, hold=idx < last and key is not None)
        pre.extend(sub_pre)
        if key is None and idx < last:
            # ``**value`` copies the items now.
            copied = _loc(ast.Dict([None], [lowered[0]]), value)
            lowered = [_bind_temp(copied, scope, pre, "ev")]
        keys.append(None if key is None else lowered[0])
        values.append(lowered[-1])
    return (pre, _loc(ast.Dict(keys, values), node))


def _lower_joined_str(node: ast.JoinedStr, scope: _Scope) -> _Lowered:
    """Lower an f-string. Format the parts before an ``await`` before it runs."""
    pre: list[ast.stmt] = []
    parts: list[ast.expr] = []
    for part in node.values:
        if not _has_await_in_node(part) or not isinstance(part, ast.FormattedValue):
            parts.append(part)
            continue
        if any(isinstance(item, ast.FormattedValue) for item in parts):
            text = _bind_temp(_loc(ast.JoinedStr(parts), node), scope, pre, "text")
            parts = [_loc(ast.FormattedValue(text, -1, None), node)]
        sub_pre, lowered = _lower_formatted(part, scope)
        pre.extend(sub_pre)
        parts.append(lowered)
    return (pre, _loc(ast.JoinedStr(parts), node))


def _lower_formatted(part: ast.FormattedValue, scope: _Scope) -> _Lowered:
    pre, value = _lower_expr(part.value, scope)
    spec = part.format_spec
    if spec is not None and _has_await_in_node(spec):
        value = _freeze(value, scope, pre)
        pre_s, spec = _lower_expr(spec, scope)
        pre.extend(pre_s)
    return (pre, _loc(ast.FormattedValue(value, part.conversion, spec), part))


def _lower_simple_expr(expr: ast.expr, scope: _Scope) -> _Lowered | None:
    if isinstance(expr, ast.BinOp):
        pre, pair = _lower_seq([expr.left, expr.right], scope)
        return (pre, _loc(ast.BinOp(pair[0], expr.op, pair[1]), expr))
    if isinstance(expr, ast.UnaryOp):
        if isinstance(expr.op, ast.Not):
            return _lower_cond(expr, scope)
        pre, op_val = _lower_expr(expr.operand, scope)
        return (pre, _loc(ast.UnaryOp(expr.op, op_val), expr))
    if isinstance(expr, ast.Attribute):
        pre, val = _lower_expr(expr.value, scope)
        return (pre, _loc(ast.Attribute(val, expr.attr, expr.ctx), expr))
    if isinstance(expr, ast.Subscript):
        return _lower_subscript(expr, scope)
    if isinstance(expr, ast.List):
        pre, elts = _lower_seq(expr.elts, scope)
        return (pre, _loc(ast.List(elts, expr.ctx), expr))
    if isinstance(expr, ast.Tuple):
        pre, elts = _lower_seq(expr.elts, scope)
        return (pre, _loc(ast.Tuple(elts, expr.ctx), expr))
    if isinstance(expr, ast.Set):
        pre, elts = _lower_seq(expr.elts, scope)
        return (pre, _loc(ast.Set(elts), expr))
    if isinstance(expr, ast.Dict):
        return _lower_dict(expr, scope)
    if isinstance(expr, ast.JoinedStr):
        return _lower_joined_str(expr, scope)
    if isinstance(expr, ast.FormattedValue):
        return _lower_formatted(expr, scope)
    if isinstance(expr, ast.Starred):
        pre, val = _lower_expr(expr.value, scope)
        return (pre, _loc(ast.Starred(val, expr.ctx), expr))
    if isinstance(expr, ast.Yield) and expr.value is not None:
        if type(expr.value) is ast.Await:
            pre, inner = _lower_expr(expr.value.value, scope)
            return (pre, _loc(ast.Yield(_suspend(inner, expr.value)), expr))
        pre, val = _lower_expr(expr.value, scope)
        return (pre, _loc(ast.Yield(val), expr))
    return None


def _lower_expr(expr: ast.expr, scope: _Scope) -> _Lowered:
    if not _has_await_in_node(expr):
        return ([], expr)
    if type(expr) is ast.Await:
        pre, inner = _lower_expr(expr.value, scope)
        return (pre, _bind_temp(_suspend(inner, expr), scope, pre, "aw"))
    if isinstance(expr, _ExitTrue):
        if type(expr.value) is ast.Await:
            pre, lowered = _lower_cond(expr, scope)
            return (pre, _bind_temp(lowered, scope, pre, "ex"))
        pre, inner = _lower_expr(expr.value, scope)
        return (pre, _loc(_ExitTrue(value=inner), expr))
    if isinstance(expr, ast.BoolOp):
        return _lower_boolop(expr, scope)
    if isinstance(expr, ast.IfExp):
        return _lower_ifexp(expr, scope)
    if isinstance(expr, ast.Compare):
        return _lower_compare(expr, scope)
    if isinstance(expr, _COMPREHENSIONS) and _awaits_first_iter_only(expr):
        first = expr.generators[0]
        pre, first.iter = _lower_expr(first.iter, scope)
        return (pre, expr)
    if isinstance(expr, (ast.ListComp, ast.SetComp, ast.DictComp)):
        return _lower_comprehension(expr, scope)
    if isinstance(expr, ast.NamedExpr):
        pre, val = _lower_expr(expr.value, scope)
        pre.append(_set_name(expr.target.id, val, expr))
        return (pre, _load(expr.target.id, expr))
    if isinstance(expr, ast.Call):
        return _lower_call(expr, scope)
    simple = _lower_simple_expr(expr, scope)
    if simple is None:
        scope.error(expr, f"await is not supported inside {type(expr).__name__}")
    return simple


# --- Statements ------------------------------------------------------------


def _lower_target(target: ast.expr, scope: _Scope) -> _Lowered:
    if not _has_await_in_node(target):
        return ([], target)
    if isinstance(target, ast.Attribute):
        pre, val = _lower_expr(target.value, scope)
        return (pre, _loc(ast.Attribute(val, target.attr, target.ctx), target))
    if isinstance(target, ast.Subscript):
        return _lower_subscript(target, scope)
    return ([], target)


def _store(target: ast.expr, value: ast.expr, scope: _Scope) -> list[ast.stmt]:
    """Store ``value`` in ``target``. Each target is evaluated just before it."""
    if not _has_await_in_node(target):
        return [_loc(ast.Assign([target], value), target)]
    if not isinstance(target, (ast.Tuple, ast.List)):
        pre, place = _lower_target(target, scope)
        return [*pre, _loc(ast.Assign([place], value), target)]
    parts: list[ast.expr] = []
    stores: list[ast.stmt] = []
    for elt in target.elts:
        part = scope.new_name("part")
        held: ast.expr = ast.Name(part, ast.Store())
        inner = elt
        if isinstance(elt, ast.Starred):
            held = ast.Starred(held, ast.Store())
            inner = elt.value
        parts.append(held)
        stores.extend(_store(inner, _load(part, elt), scope))
    unpack = ast.Assign([ast.Tuple(parts, ast.Store())], value)
    return [_loc(unpack, target), *stores]


def _lower_assign_stmt(stmt: ast.Assign, scope: _Scope) -> list[ast.stmt]:
    if (
        len(stmt.targets) == 1
        and isinstance(stmt.targets[0], ast.Name)
        and type(stmt.value) is ast.Await
    ):
        pre, inner = _lower_expr(stmt.value.value, scope)
        return [*pre, _loc(ast.Assign(stmt.targets, _suspend(inner, stmt.value)), stmt)]
    pre, val = _lower_expr(stmt.value, scope)
    if not any(_has_await_in_node(target) for target in stmt.targets):
        return [*pre, _loc(ast.Assign(stmt.targets, val), stmt)]
    if len(stmt.targets) == 1:
        val = _freeze(val, scope, pre)
        return [*pre, *_store(stmt.targets[0], val, scope)]
    if not isinstance(val, ast.Constant):
        val = _bind_temp(val, scope, pre, "av")
    for target in stmt.targets:
        pre.extend(_store(target, copy.deepcopy(val), scope))
    return pre


def _lower_ann_assign_stmt(stmt: ast.AnnAssign, scope: _Scope) -> list[ast.stmt]:
    if stmt.value is None:
        return [stmt]
    if isinstance(stmt.target, ast.Name) and type(stmt.value) is ast.Await:
        pre, inner = _lower_expr(stmt.value.value, scope)
        value: ast.expr = _suspend(inner, stmt.value)
        made = ast.AnnAssign(stmt.target, stmt.annotation, value, stmt.simple)
        return [*pre, _loc(made, stmt)]
    pre, value = _lower_expr(stmt.value, scope)
    if _has_await_in_node(stmt.target):
        value = _freeze(value, scope, pre)
    pre_t, target = _lower_target(stmt.target, scope)
    if not isinstance(target, (ast.Name, ast.Attribute, ast.Subscript)):
        scope.error(stmt, "invalid annotated assignment target")
    made = ast.AnnAssign(target, stmt.annotation, value, stmt.simple)
    return [*pre, *pre_t, _loc(made, stmt)]


def _is_scalar(expr: ast.expr, scope: _Scope) -> bool:
    """Return whether ``expr`` is known to be a number or a text."""
    ctx = scope.ctx
    ctx.func_stack.append(scope.node)
    try:
        known, local = _enclosing_context(ctx)
    finally:
        ctx.func_stack.pop()
    kind = expr_type_of(expr, known, local)
    return kind is not None and set(ast.unparse(kind).split(" | ")) <= _SCALARS


def _lower_aug_assign_stmt(stmt: ast.AugAssign, scope: _Scope) -> list[ast.stmt]:
    """Lower ``target op= value``. Read the old value before an ``await``."""
    target: ast.expr = stmt.target
    pre: list[ast.stmt] = []
    awaits = _has_await_in_node(stmt.value)
    if not awaits:
        pre, target = _lower_target(target, scope)
    elif isinstance(target, ast.Attribute):
        pre, owner = _lower_expr(target.value, scope)
        owner = _freeze(owner, scope, pre)
        target = _loc(ast.Attribute(owner, target.attr, target.ctx), target)
    elif isinstance(target, ast.Subscript):
        pre, target = _lower_subscript(target, scope, hold=True)
    if not isinstance(target, (ast.Name, ast.Attribute, ast.Subscript)):
        scope.error(stmt, "invalid augmented assignment target")
    if not awaits or (
        isinstance(target, ast.Name) and target.id not in scope.volatile
    ):
        pre_v, value = _lower_expr(stmt.value, scope)
        return [*pre, *pre_v, _loc(ast.AugAssign(target, stmt.op, value), stmt)]
    read = copy.deepcopy(target)
    read.ctx = ast.Load()
    is_scalar = not isinstance(target, ast.Name) and _is_scalar(read, scope)
    old = _bind_temp(read, scope, pre, "old")
    pre_v, value = _lower_expr(stmt.value, scope)
    pre.extend(pre_v)
    if is_scalar:
        # Compute in the store, so that the target gives the type of the result.
        value = ast.BinOp(old, stmt.op, value)
        return [*pre, _loc(ast.Assign([target], value), stmt)]
    # A list, a set, or a dict changes in place.
    changed = ast.AugAssign(ast.Name(old.id, ast.Store()), stmt.op, value)
    return [*pre, _loc(changed, stmt), _loc(ast.Assign([target], old), stmt)]


def _lower_while_stmt(stmt: ast.While, scope: _Scope) -> list[ast.stmt]:
    body = _lower_stmts(stmt.body, scope)
    orelse = _lower_stmts(stmt.orelse, scope)
    if not _has_await_in_node(stmt.test):
        return [_loc(ast.While(stmt.test, body, orelse), stmt)]
    done = scope.new_name("wdone") if orelse else None
    tests = [stmt.test]
    if isinstance(stmt.test, ast.BoolOp) and isinstance(stmt.test.op, ast.And):
        tests = stmt.test.values
    checks: list[ast.stmt] = []
    for test in tests:
        pre, lowered = _lower_cond(test, scope)
        leave: list[ast.stmt] = [_loc(ast.Break(), test)]
        if done is not None:
            leave.insert(0, _set_name(done, ast.Constant(True), test))
        checks.extend(pre)
        checks.append(_loc(ast.If(_negated(lowered, test), leave, []), test))
    loop = _loc(ast.While(ast.Constant(True), [*checks, *body], []), stmt)
    if done is None:
        return [loop]
    init = _set_name(done, ast.Constant(False), stmt)
    return [init, loop, _loc(ast.If(_load(done, stmt), orelse, []), stmt)]


def _lower_with_stmt(
    stmt: ast.With | ast.AsyncWith, scope: _Scope
) -> list[ast.stmt]:
    """Lower ``with a, await b``. ``a`` is entered before ``b`` is evaluated."""
    cls = type(stmt)
    first, *rest = stmt.items
    pre, expr = _lower_expr(first.context_expr, scope)
    body = stmt.body
    items = [ast.withitem(expr, first.optional_vars)]
    if any(_has_await_in_node(item) for item in rest):
        body = [_loc(cls(rest, body), stmt)]
    else:
        items.extend(rest)
    return [*pre, _loc(cls(items, _lower_stmts(body, scope)), stmt)]


def _lower_compound_stmt(stmt: ast.stmt, scope: _Scope) -> list[ast.stmt] | None:
    if isinstance(stmt, ast.If):
        body = _lower_stmts(stmt.body, scope)
        return _lower_if(stmt.test, body, _lower_stmts(stmt.orelse, scope), stmt, scope)
    if isinstance(stmt, ast.While):
        return _lower_while_stmt(stmt, scope)
    if isinstance(stmt, (ast.For, ast.AsyncFor)):
        pre, it = _lower_expr(stmt.iter, scope)
        body = _lower_stmts(stmt.body, scope)
        orelse = _lower_stmts(stmt.orelse, scope)
        built = type(stmt)(stmt.target, it, body, orelse)
        return [*pre, _loc(built, stmt)]
    if isinstance(stmt, (ast.With, ast.AsyncWith)):
        return _lower_with_stmt(stmt, scope)
    if isinstance(stmt, ast.Try):
        handlers = [
            _loc(ast.ExceptHandler(h.type, h.name, _lower_stmts(h.body, scope)), h)
            for h in stmt.handlers
        ]
        return [
            _loc(
                ast.Try(
                    _lower_stmts(stmt.body, scope),
                    handlers,
                    _lower_stmts(stmt.orelse, scope),
                    _lower_stmts(stmt.finalbody, scope),
                ),
                stmt,
            )
        ]
    return None


def _lower_simple_stmt(stmt: ast.stmt, scope: _Scope) -> list[ast.stmt] | None:
    if isinstance(stmt, ast.Return) and stmt.value is not None:
        if type(stmt.value) is ast.Await:
            pre, inner = _lower_expr(stmt.value.value, scope)
            return [*pre, _loc(ast.Return(_suspend(inner, stmt.value)), stmt)]
        pre, val = _lower_expr(stmt.value, scope)
        return [*pre, _loc(ast.Return(val), stmt)]
    if isinstance(stmt, ast.Raise) and stmt.exc is not None:
        parts = [part for part in (stmt.exc, stmt.cause) if part is not None]
        pre, lowered = _lower_seq(parts, scope)
        cause = lowered[1] if stmt.cause is not None else None
        return [*pre, _loc(ast.Raise(lowered[0], cause), stmt)]
    if isinstance(stmt, ast.Delete):
        stmts: list[ast.stmt] = []
        for target in stmt.targets:
            pre, lowered_target = _lower_target(target, scope)
            stmts.extend(pre)
            stmts.append(_loc(ast.Delete([lowered_target]), stmt))
        return stmts
    if isinstance(stmt, ast.Assert):
        args = [] if stmt.msg is None else [stmt.msg]
        error = ast.Call(ast.Name("AssertionError", ast.Load()), args, [])
        raised = _lower_stmts([_loc(ast.Raise(error, None), stmt)], scope)
        return _lower_if(_negated(stmt.test, stmt.test), raised, [], stmt, scope)
    return None


def _lower_stmt(stmt: ast.stmt, scope: _Scope) -> list[ast.stmt]:
    if _is_nested_scope(stmt):
        return [stmt]
    if isinstance(stmt, ast.Expr):
        if type(stmt.value) is ast.Await:
            pre, inner = _lower_expr(stmt.value.value, scope)
            return [*pre, _loc(ast.Expr(_suspend(inner, stmt.value)), stmt)]
        pre, val = _lower_expr(stmt.value, scope)
        return [*pre, _loc(ast.Expr(val), stmt)]
    if isinstance(stmt, ast.Assign):
        return _lower_assign_stmt(stmt, scope)
    if isinstance(stmt, ast.AnnAssign):
        return _lower_ann_assign_stmt(stmt, scope)
    if isinstance(stmt, ast.AugAssign):
        return _lower_aug_assign_stmt(stmt, scope)
    simple = _lower_simple_stmt(stmt, scope)
    if simple is not None:
        return simple
    compound = _lower_compound_stmt(stmt, scope)
    return compound if compound is not None else [stmt]


def _lower_stmts(stmts: list[ast.stmt], scope: _Scope) -> list[ast.stmt]:
    out: list[ast.stmt] = []
    for stmt in stmts:
        if _has_await_in_node(stmt):
            out.extend(_lower_stmt(stmt, scope))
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
    node.body = _lower_stmts(node.body, _scope_of(node, ctx))
    return node
