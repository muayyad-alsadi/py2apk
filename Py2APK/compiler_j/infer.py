"""Write the types that a source file leaves out.

The indexer and the compiler both run this pass on the syntax tree, so they
read the same annotations. A type is written only when the source gives one
answer. In all other cases the tree does not change, and the compiler asks
for the annotation.
"""

from __future__ import annotations

import ast
import copy
from collections.abc import Iterator
from dataclasses import dataclass, field

from Py2APK.compiler_j.generic import (
    GROWN_LIST,
    _is_empty_container,
    is_constant_value,
)
from Py2APK.compiler_j.types import JasminCompilerError

_Function = ast.FunctionDef | ast.AsyncFunctionDef
_GROW_CALLS = frozenset(
    {"append", "extend", "insert", "pop", "remove", "clear", "sort", "reverse"}
)
"""The method names that change the size or the order of a list."""

_METHOD_KINDS = ("property", "staticmethod")


class InferredField(ast.AnnAssign):
    """A field that only an assignment shows. A base class can own it."""


def method_kind(node: ast.AST) -> str:
    """Return ``property``, ``staticmethod``, ``setter``, or an empty string."""
    found = getattr(node, "decorator_list", [])
    if len(found) != 1:
        return ""
    decorator = found[0]
    if isinstance(decorator, ast.Name):
        return decorator.id if decorator.id in _METHOD_KINDS else ""
    if (
        isinstance(decorator, ast.Attribute)
        and decorator.attr == "setter"
        and isinstance(decorator.value, ast.Name)
        and isinstance(node, ast.FunctionDef)
        and decorator.value.id == node.name
    ):
        return "setter"
    return ""

_Types = dict[str, ast.expr]

_LITERALS: tuple[tuple[type, str], ...] = (
    (bool, "bool"),
    (int, "int"),
    (float, "float"),
    (str, "str"),
    (bytes, "bytes"),
)
_BUILTIN_RESULTS = {
    "str": "str",
    "int": "int",
    "float": "float",
    "bool": "bool",
    "len": "int",
    "chr": "str",
    "ord": "int",
    "format": "str",
}
_NUMBERS = ("int", "float")
_STR_RESULTS = frozenset(
    {
        "lower",
        "upper",
        "strip",
        "lstrip",
        "rstrip",
        "replace",
        "join",
        "title",
        "format",
        "format_map",
    }
)


@dataclass
class _Known:
    """The functions, classes, and constants that a module names."""

    returns: dict[str, ast.expr] = field(default_factory=dict)
    classes: set[str] = field(default_factory=set)
    names: _Types = field(default_factory=dict)
    fields: _Types = field(default_factory=dict)
    methods: dict[str, ast.expr] = field(default_factory=dict)
    records: frozenset[str] = frozenset()
    class_methods: dict[str, _Types] = field(default_factory=dict)


def _named(name: str, origin: ast.AST) -> ast.expr:
    return ast.copy_location(ast.Name(name, ast.Load()), origin)


def _none(origin: ast.AST) -> ast.expr:
    return ast.copy_location(ast.Constant(None), origin)


def _is_none(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _subscript(name: str, items: list[ast.expr], origin: ast.AST) -> ast.expr:
    inner = items[0] if len(items) == 1 else ast.Tuple(items, ast.Load())
    made = ast.Subscript(ast.Name(name, ast.Load()), inner, ast.Load())
    return ast.fix_missing_locations(ast.copy_location(made, origin))


def _subscript_parts(node: ast.expr) -> tuple[str, list[ast.expr]] | None:
    if not isinstance(node, ast.Subscript) or not isinstance(node.value, ast.Name):
        return None
    if isinstance(node.slice, ast.Tuple):
        return node.value.id, list(node.slice.elts)
    return node.value.id, [node.slice]


def _is_ellipsis(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value is Ellipsis


def _text(node: ast.expr) -> str:
    return ast.unparse(node)


def _optional(node: ast.expr) -> ast.expr:
    if "None" in _text(node).split(" | "):
        return node
    made = ast.BinOp(node, ast.BitOr(), ast.Constant(None))
    return ast.fix_missing_locations(ast.copy_location(made, node))


def _join(left: ast.expr | None, right: ast.expr | None) -> ast.expr | None:
    """Return one type for two values, or ``None`` when there is no one type."""
    if left is None or right is None:
        return None
    if _text(left) == _text(right):
        return left
    if _is_none(left):
        return _optional(right)
    if _is_none(right):
        return _optional(left)
    if _text(_optional(left)) == _text(_optional(right)):
        return _optional(left)
    if _text(left) in _NUMBERS and _text(right) in _NUMBERS:
        return _named("float", left)
    return None


def _join_all(kinds: list[ast.expr | None]) -> ast.expr | None:
    if not kinds:
        return None
    result = kinds[0]
    for kind in kinds[1:]:
        result = _join(result, kind)
    return result


class _Reader:
    """Read the type of an expression from the syntax only."""

    def __init__(self, known: _Known, local: _Types) -> None:
        self.known = known
        self.local = local

    def type_of(self, node: ast.expr) -> ast.expr | None:
        method = getattr(self, f"_{type(node).__name__.lower()}", None)
        return None if method is None else method(node)

    def _constant(self, node: ast.Constant) -> ast.expr | None:
        if node.value is None:
            return _none(node)
        for kind, name in _LITERALS:
            if isinstance(node.value, kind):
                return _named(name, node)
        return None

    def _joinedstr(self, node: ast.JoinedStr) -> ast.expr:
        return _named("str", node)

    def _compare(self, node: ast.Compare) -> ast.expr:
        return _named("bool", node)

    def _unaryop(self, node: ast.UnaryOp) -> ast.expr | None:
        if isinstance(node.op, ast.Not):
            return _named("bool", node)
        return self.type_of(node.operand)

    def _boolop(self, node: ast.BoolOp) -> ast.expr | None:
        return _join_all([self.type_of(value) for value in node.values])

    def _ifexp(self, node: ast.IfExp) -> ast.expr | None:
        return _join(self.type_of(node.body), self.type_of(node.orelse))

    def _binop(self, node: ast.BinOp) -> ast.expr | None:
        container = self._container_binop(node)
        if container is not None:
            return container
        left = self.type_of(node.left)
        if left is None:
            return None
        if _text(left) == "str":
            return left if isinstance(node.op, ast.Mod | ast.Mult) else self._same(node)
        right = self.type_of(node.right)
        if right is None or not {_text(left), _text(right)} <= set(_NUMBERS):
            return None
        if isinstance(node.op, ast.Div):
            return _named("float", node)
        return None if isinstance(node.op, ast.Pow) else _join(left, right)

    def _container_binop(self, node: ast.BinOp) -> ast.expr | None:
        if isinstance(node.op, ast.BitOr):
            left = self.type_of(node.left)
            right = self.type_of(node.right)
            if _is_empty_dict(node.left) and _dict_parts(right) is not None:
                return right
            if _is_empty_dict(node.right) and _dict_parts(left) is not None:
                return left
            left_dict = _dict_parts(left)
            right_dict = _dict_parts(right)
            if left_dict is not None and right_dict is not None:
                key = _join(left_dict[0], right_dict[0])
                if key is None:
                    return None
                val = _join_dict_value(left_dict[1], right_dict[1], node)
                return _subscript("dict", [key, val], node)
        if isinstance(node.op, ast.BitOr | ast.BitAnd | ast.Sub | ast.BitXor):
            left_set = _set_parts(self.type_of(node.left))
            right_set = _set_parts(self.type_of(node.right))
            if left_set is not None and right_set is not None:
                item = _join(left_set, right_set)
                return None if item is None else _subscript("set", [item], node)
        return None

    def _same(self, node: ast.BinOp) -> ast.expr | None:
        left, right = self.type_of(node.left), self.type_of(node.right)
        if left is None or right is None or _text(left) != _text(right):
            return None
        return left

    def _list(self, node: ast.List) -> ast.expr | None:
        item = _join_all([self.type_of(item) for item in node.elts])
        return None if item is None else _subscript("list", [item], node)

    def _tuple(self, node: ast.Tuple) -> ast.expr | None:
        items = [self.type_of(item) for item in node.elts]
        found = [item for item in items if item is not None]
        if not items or len(found) != len(items):
            return None
        return _subscript("tuple", found, node)

    def _set(self, node: ast.Set) -> ast.expr | None:
        item = _join_all([self.type_of(item) for item in node.elts])
        return None if item is None else _subscript("set", [item], node)

    def _dict(self, node: ast.Dict) -> ast.expr | None:
        key_types: list[ast.expr | None] = []
        val_types: list[ast.expr | None] = []
        for key_node, val_node in zip(node.keys, node.values, strict=True):
            if key_node is None:
                parts = _dict_parts(self.type_of(val_node))
                if parts is None:
                    return None
                key_types.append(parts[0])
                val_types.append(parts[1])
                continue
            key_types.append(self.type_of(key_node))
            val_types.append(self.type_of(val_node))
        key = _join_all(key_types)
        value = _join_dict_values(val_types, node)
        if key is None or value is None:
            return None
        return _subscript("dict", [key, value], node)

    def _name(self, node: ast.Name) -> ast.expr | None:
        return self.local.get(node.id) or self.known.names.get(node.id)

    def _attribute(self, node: ast.Attribute) -> ast.expr | None:
        if isinstance(node.value, ast.Name) and node.value.id == "self":
            return self.known.fields.get(node.attr)
        return None

    def _await(self, node: ast.Await) -> ast.expr | None:
        return self.type_of(node.value)

    def _subscript(self, node: ast.Subscript) -> ast.expr | None:
        receiver = self.type_of(node.value)
        if receiver is None:
            return None
        text = _text(receiver)
        if isinstance(node.slice, ast.Slice):
            if text in {"str", "bytes"}:
                return receiver
            parts = _subscript_parts(receiver)
            if parts is not None and parts[0] in {"list", GROWN_LIST, "tuple"}:
                return receiver
            return None
        if text == "str":
            return _named("str", node)
        if text == "bytes":
            return _named("int", node)
        parts = _subscript_parts(receiver)
        if parts is None:
            return None
        head, args = parts
        if head in {"list", GROWN_LIST} and len(args) == 1:
            return args[0]
        if head == "dict" and len(args) == 2:
            return args[1]
        if head == "tuple" and args:
            if len(args) == 2 and _is_ellipsis(args[1]):
                return args[0]
            if (
                isinstance(node.slice, ast.Constant)
                and isinstance(node.slice.value, int)
                and not isinstance(node.slice.value, bool)
            ):
                idx = node.slice.value
                if -len(args) <= idx < len(args):
                    return args[idx]
            return _join_all(list(args))
        return None

    def _comp_reader(self, generators: list[ast.comprehension]) -> _Reader:
        child = dict(self.local)
        unclear: set[str] = set()
        for gen in generators:
            elem = _Reader(self.known, child).iter_element_type(gen.iter)
            _bind_target(gen.target, elem, child, unclear)
        return _Reader(self.known, child)

    def _listcomp(self, node: ast.ListComp) -> ast.expr | None:
        item = self._comp_reader(node.generators).type_of(node.elt)
        return None if item is None else _subscript("list", [item], node)

    def _setcomp(self, node: ast.SetComp) -> ast.expr | None:
        item = self._comp_reader(node.generators).type_of(node.elt)
        return None if item is None else _subscript("set", [item], node)

    def _dictcomp(self, node: ast.DictComp) -> ast.expr | None:
        reader = self._comp_reader(node.generators)
        key = reader.type_of(node.key)
        value = reader.type_of(node.value)
        if key is None or value is None:
            return None
        return _subscript("dict", [key, value], node)

    def _generatorexp(self, node: ast.GeneratorExp) -> ast.expr | None:
        item = self._comp_reader(node.generators).type_of(node.elt)
        return None if item is None else _subscript("Iterator", [item], node)

    def _iter_call_element(self, node: ast.Call) -> ast.expr | None:
        if isinstance(node.func, ast.Name):
            name = node.func.id
            if name == "range":
                return _named("int", node)
            if name == "enumerate" and node.args:
                elem = self.iter_element_type(node.args[0])
                if elem is None:
                    return None
                return _subscript("tuple", [_named("int", node), elem], node)
            if name == "reversed" and node.args:
                return self.iter_element_type(node.args[0])
            if name == "filter" and len(node.args) >= 2:
                return self.iter_element_type(node.args[1])
            if name == "zip" and node.args:
                elems = [self.iter_element_type(arg) for arg in node.args]
                found = [e for e in elems if e is not None]
                return (
                    _subscript("tuple", found, node)
                    if len(found) == len(elems)
                    else None
                )
            if name == "map" and len(node.args) >= 2 and isinstance(node.args[0], ast.Name):
                return self._called_name(node.args[0])
            return None
        if not isinstance(node.func, ast.Attribute) or node.args or node.keywords:
            return None
        rec = self.type_of(node.func.value)
        parts = None if rec is None else _subscript_parts(rec)
        if parts is None or parts[0] != "dict" or len(parts[1]) != 2:
            return None
        key, value = parts[1]
        if node.func.attr == "keys":
            return key
        if node.func.attr == "values":
            return value
        if node.func.attr == "items":
            return _subscript("tuple", [key, value], node)
        return None

    def iter_element_type(self, node: ast.expr) -> ast.expr | None:
        """Return the element type yielded when iterating over ``node``."""
        if isinstance(node, ast.Call):
            found = self._iter_call_element(node)
            if found is not None:
                return found
        seq = self.type_of(node)
        if seq is None:
            return None
        text = _text(seq)
        if text == "str":
            return _named("str", node)
        if text == "bytes":
            return _named("int", node)
        parts = _subscript_parts(seq)
        if parts is None:
            return None
        head, args = parts
        if head in {"list", GROWN_LIST, "set", "Iterator", "Iterable", "Sequence"}:
            return args[0] if len(args) == 1 else None
        if head == "Generator" and args:
            return args[0]
        if head == "dict" and len(args) == 2:
            return args[0]
        if head == "tuple" and args:
            if len(args) == 2 and _is_ellipsis(args[1]):
                return args[0]
            return _join_all(list(args))
        return None

    def _call(self, node: ast.Call) -> ast.expr | None:
        func = node.func
        if isinstance(func, ast.Name):
            return self._call_builtin_or_name(node, func)
        if not isinstance(func, ast.Attribute):
            return None
        if isinstance(func.value, ast.Name) and func.value.id == "self":
            return self.known.methods.get(func.attr)
        receiver = self.type_of(func.value)
        if receiver is None:
            return None
        methods = self.known.class_methods.get(_text(receiver))
        if methods is not None:
            return methods.get(func.attr)
        if _text(receiver) == "str":
            if func.attr in _STR_RESULTS:
                return _named("str", node)
            if func.attr == "split":
                return _subscript("list", [_named("str", node)], node)
            return None
        parts = _subscript_parts(receiver)
        if parts is not None and parts[0] == "dict" and len(parts[1]) == 2:
            val = parts[1][1]
            if func.attr == "get":
                if len(node.args) >= 2:
                    return _join(val, self.type_of(node.args[1]))
                if len(node.args) == 1:
                    return _optional(val)
            if func.attr == "pop":
                if len(node.args) >= 2:
                    return _join(val, self.type_of(node.args[1]))
                if len(node.args) == 1:
                    return val
        if (
            parts is not None
            and parts[0] in {"list", GROWN_LIST}
            and len(parts[1]) == 1
            and func.attr == "pop"
        ):
            return parts[1][0]
        return None

    def _call_builtin_or_name(self, node: ast.Call, func: ast.Name) -> ast.expr | None:
        name = func.id
        if name in {"max", "min"} and node.args:
            if len(node.args) == 1:
                elem = self.iter_element_type(node.args[0])
                default = next(
                    (kw.value for kw in node.keywords if kw.arg == "default"), None
                )
                return elem if default is None else _join(elem, self.type_of(default))
            return _join_all([self.type_of(arg) for arg in node.args])
        if name in {"sorted", "list"} and len(node.args) == 1:
            elem = self.iter_element_type(node.args[0])
            return None if elem is None else _subscript("list", [elem], node)
        if name == "set" and len(node.args) == 1:
            elem = self.iter_element_type(node.args[0])
            return None if elem is None else _subscript("set", [elem], node)
        if name == "sum" and 1 <= len(node.args) <= 2:
            elem = self.iter_element_type(node.args[0])
            if len(node.args) == 2:
                return _join(elem, self.type_of(node.args[1]))
            return elem
        if name == "abs" and len(node.args) == 1:
            return self.type_of(node.args[0])
        if name in {"any", "all", "isinstance", "callable"}:
            return _named("bool", node)
        return self._called_name(func)

    def _called_name(self, func: ast.Name) -> ast.expr | None:
        if func.id in self.known.classes:
            return _named(func.id, func)
        if func.id in self.known.returns:
            return self.known.returns[func.id]
        result = _BUILTIN_RESULTS.get(func.id)
        return None if result is None else _named(result, func)


def _own_nodes(body: list[ast.stmt]) -> Iterator[ast.AST]:
    """Yield the nodes of a function, without its inner functions."""
    pending: list[ast.AST] = list(reversed(body))
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, _Function | ast.Lambda | ast.ClassDef):
            pending.extend(reversed(list(ast.iter_child_nodes(node))))


def _is_empty_dict(node: ast.expr) -> bool:
    return _is_empty_container(node) and not isinstance(node, ast.List) and (
        isinstance(node, ast.Dict)
        or (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "dict"
        )
    )


def _dict_parts(kind: ast.expr | None) -> tuple[ast.expr, ast.expr] | None:
    if kind is None:
        return None
    parts = _subscript_parts(kind)
    if parts is None or parts[0] != "dict" or len(parts[1]) != 2:
        return None
    return parts[1][0], parts[1][1]


def _set_parts(kind: ast.expr | None) -> ast.expr | None:
    if kind is None:
        return None
    parts = _subscript_parts(kind)
    if parts is None or parts[0] != "set" or len(parts[1]) != 1:
        return None
    return parts[1][0]


def _join_dict_value(
    left: ast.expr, right: ast.expr, origin: ast.AST
) -> ast.expr:
    joined = _join(left, right)
    return joined if joined is not None else _named("object", origin)


def _join_dict_values(
    kinds: list[ast.expr | None], origin: ast.AST
) -> ast.expr | None:
    if not kinds:
        return None
    result = kinds[0]
    if result is None:
        return None
    for kind in kinds[1:]:
        if kind is None:
            return None
        result = _join_dict_value(result, kind, origin)
    return result


def _parameters(node: _Function, known: _Known) -> _Types:
    """Return the parameter types. Write the type of a literal default."""
    reader = _Reader(known, {})
    positional = node.args.posonlyargs + node.args.args
    defaults = node.args.defaults
    for argument, default in zip(
        positional[len(positional) - len(defaults) :], defaults, strict=True
    ):
        if argument.annotation is None and not _is_none(default):
            argument.annotation = reader.type_of(default)
    for argument, default in zip(
        node.args.kwonlyargs, node.args.kw_defaults, strict=True
    ):
        if (
            default is not None
            and argument.annotation is None
            and not _is_none(default)
        ):
            argument.annotation = reader.type_of(default)
    types: _Types = {
        argument.arg: argument.annotation
        for argument in (*positional, *node.args.kwonlyargs)
        if argument.annotation is not None
    }
    if node.args.vararg is not None:
        if node.args.vararg.annotation is None:
            raise JasminCompilerError(
                f"parameter '*{node.args.vararg.arg}' requires a type annotation"
            )
        types[node.args.vararg.arg] = _subscript(
            "tuple",
            [node.args.vararg.annotation, ast.Constant(Ellipsis)],
            node.args.vararg,
        )
    if node.args.kwarg is not None:
        if node.args.kwarg.annotation is None:
            raise JasminCompilerError(
                f"parameter '**{node.args.kwarg.arg}' requires a type annotation"
            )
        types[node.args.kwarg.arg] = _subscript(
            "dict",
            [_named("str", node.args.kwarg), node.args.kwarg.annotation],
            node.args.kwarg,
        )
    return types


def _bind_name(
    name: str, kind: ast.expr | None, types: _Types, unclear: set[str]
) -> None:
    if name in unclear:
        return
    if name in types:
        kind = _join(types[name], kind)
    if kind is None:
        unclear.add(name)
        types.pop(name, None)
        return
    types[name] = kind


def _bind_target(
    target: ast.expr, kind: ast.expr | None, types: _Types, unclear: set[str]
) -> None:
    if isinstance(target, ast.Name):
        _bind_name(target.id, kind, types, unclear)
        return
    if not isinstance(target, ast.Tuple | ast.List):
        return
    if kind is None:
        for elt in target.elts:
            _bind_target(elt, None, types, unclear)
        return
    parts = _subscript_parts(kind)
    if parts is not None and parts[0] == "tuple":
        args = parts[1]
        if len(args) == 2 and _is_ellipsis(args[1]):
            for elt in target.elts:
                _bind_target(elt, args[0], types, unclear)
            return
        if len(args) == len(target.elts):
            for elt, arg in zip(target.elts, args, strict=True):
                _bind_target(elt, arg, types, unclear)
            return
    if parts is not None and parts[0] in {"list", GROWN_LIST} and len(parts[1]) == 1:
        for elt in target.elts:
            _bind_target(elt, parts[1][0], types, unclear)
        return
    if _text(kind) == "str":
        for elt in target.elts:
            _bind_target(elt, _named("str", target), types, unclear)
        return
    for elt in target.elts:
        _bind_target(elt, None, types, unclear)


def _entered_type(
    context: ast.expr, known: _Known, types: _Types, *, is_async: bool
) -> ast.expr | None:
    """Return the type that a ``with`` binds to its target, or ``None``."""
    manager = _Reader(known, types).type_of(context)
    if manager is None:
        return None
    methods = known.class_methods.get(_text(manager))
    if methods is None:
        return None
    return methods.get("__aenter__" if is_async else "__enter__")


def _local_types(
    node: _Function, known: _Known, outer: _Types | None = None
) -> _Types:
    """Return the types of the names that have one clear type."""
    types: _Types = dict(outer) if outer else {}
    types.update(_parameters(node, known))
    args = node.args.posonlyargs + node.args.args
    if "self" in known.names and "self" not in types and args and args[0].arg == "self":
        types["self"] = known.names["self"]
    unclear: set[str] = set()
    for item in _own_nodes(node.body):
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            types[item.target.id] = item.annotation
            unclear.discard(item.target.id)
            continue
        if isinstance(item, ast.Assign):
            kind = _Reader(known, types).type_of(item.value)
            for target in item.targets:
                _bind_target(target, kind, types, unclear)
            continue
        if isinstance(item, ast.For | ast.AsyncFor):
            elem = _Reader(known, types).iter_element_type(item.iter)
            _bind_target(item.target, elem, types, unclear)
            continue
        if isinstance(item, ast.With | ast.AsyncWith):
            for witem in item.items:
                if witem.optional_vars is not None:
                    kind = _entered_type(
                        witem.context_expr,
                        known,
                        types,
                        is_async=isinstance(item, ast.AsyncWith),
                    )
                    _bind_target(witem.optional_vars, kind, types, unclear)
            continue
        if isinstance(item, ast.NamedExpr):
            kind = _Reader(known, types).type_of(item.value)
            _bind_name(item.target.id, kind, types, unclear)
            continue
        if isinstance(item, ast.ExceptHandler) and item.name:
            exc_type = item.type if isinstance(item.type, ast.Name) else None
            _bind_name(item.name, exc_type, types, unclear)
    return types


def _write_return(node: _Function, known: _Known) -> None:
    """Annotate the result of ``node`` when its returns have one type."""
    types = _local_types(node, known)
    if node.returns is not None:
        return
    values: list[ast.expr | None] = []
    for item in _own_nodes(node.body):
        if isinstance(item, ast.Yield | ast.YieldFrom):
            return
        if isinstance(item, ast.Return):
            values.append(item.value)
    if all(value is None for value in values) or node.name == "__init__":
        node.returns = _none(node)
        return
    reader = _Reader(known, types)
    kinds = [
        _none(node) if value is None else reader.type_of(value) for value in values
    ]
    result = _join_all(kinds)
    if result is not None and not _is_none(result):
        node.returns = result


def _field_values(node: _Function) -> Iterator[tuple[str, ast.stmt, ast.expr | None]]:
    """Yield the name, the statement, and the value of each ``self.name =``."""
    for item in _own_nodes(node.body):
        targets: list[ast.expr] = []
        if isinstance(item, ast.Assign):
            targets = item.targets
        elif isinstance(item, ast.AnnAssign):
            targets = [item.target]
        for target in targets:
            if (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id == "self"
                and isinstance(item, ast.Assign | ast.AnnAssign)
            ):
                yield target.attr, item, item.value


def _declared_fields(node: ast.ClassDef) -> _Types:
    return {
        item.target.id: item.annotation
        for item in node.body
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)
    }


def _infer_fields(node: ast.ClassDef, known: _Known) -> None:
    """Declare the fields that the methods of ``node`` assign."""
    declared = _declared_fields(node)
    methods = [item for item in node.body if isinstance(item, _Function)]
    properties = {item.name for item in methods if method_kind(item) == "property"}
    found: _Types = {}
    unclear: dict[str, ast.AST] = {}
    for method in methods:
        types = _local_types(method, known)
        for name, statement, value in _field_values(method):
            if name in declared or name in properties:
                continue
            if isinstance(statement, ast.AnnAssign):
                found[name] = statement.annotation
                declared[name] = statement.annotation
                known.fields[name] = statement.annotation
                unclear.pop(name, None)
                continue
            kind = None if value is None else _Reader(known, types).type_of(value)
            if value is not None and _is_empty_container(value):
                kind = _filled_type(name, value, methods, known)
            if name in found:
                kind = _join(found[name], kind)
            if kind is None:
                unclear[name] = statement
                continue
            found[name] = kind
            known.fields[name] = kind
    for name, kind in found.items():
        if name in unclear or _is_none(kind):
            continue
        made = InferredField(ast.Name(name, ast.Store()), kind, None, 1)
        ast.fix_missing_locations(ast.copy_location(made, kind))
        node.body.append(made)


def _filled_type(
    name: str, value: ast.expr, methods: list[_Function], known: _Known
) -> ast.expr | None:
    """Return the type of ``self.name = []`` from the values that fill it."""
    place = f"self.{name}"
    items: list[ast.expr | None] = []
    keys: list[ast.expr | None] = []
    kind = "list" if isinstance(value, ast.List) else "dict"
    for method in methods:
        reader = _Reader(known, _local_types(method, known))
        for item in _own_nodes(method.body):
            if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute):
                if _text(item.func.value) != place or not item.args:
                    continue
                if item.func.attr in {"append", "insert", "add"}:
                    items.append(reader.type_of(item.args[-1]))
                    kind = "set" if item.func.attr == "add" else kind
            if not isinstance(item, ast.Assign):
                continue
            for target in item.targets:
                if isinstance(target, ast.Subscript) and _text(target.value) == place:
                    keys.append(reader.type_of(target.slice))
                    items.append(reader.type_of(item.value))
    joined = _join_all(items)
    if joined is None or _is_none(joined):
        return None
    if kind != "dict":
        return _subscript(kind, [joined], value)
    key = _join_all(keys)
    return None if key is None else _subscript(kind, [key, joined], value)


def _is_constant(name: str, value: ast.expr) -> bool:
    """Return whether ``NAME = literal`` is a constant of the class."""
    return name.upper() == name and name[:1] != "_" and is_constant_value(value)


def _class_values(node: ast.ClassDef, known: _Known) -> list[ast.stmt]:
    """Move the field values of the class body to statements for ``__init__``."""
    moved: list[ast.stmt] = []
    for index, item in enumerate(node.body):
        statement = _annotated(item, known)
        if statement is None or statement.value is None:
            continue
        node.body[index] = statement
        if not isinstance(statement.target, ast.Name):
            continue
        if _is_constant(statement.target.id, statement.value):
            continue
        own = ast.Attribute(_named("self", item), statement.target.id, ast.Store())
        made = ast.AnnAssign(own, statement.annotation, statement.value, 0)
        moved.append(ast.fix_missing_locations(ast.copy_location(made, item)))
        statement.value = None
    return moved


def _annotated(item: ast.stmt, known: _Known) -> ast.AnnAssign | None:
    """Return ``name: T = value`` for ``name = value``."""
    if isinstance(item, ast.AnnAssign):
        return item
    if not isinstance(item, ast.Assign) or len(item.targets) != 1:
        return None
    target = item.targets[0]
    kind = _Reader(known, {}).type_of(item.value)
    if kind is None or _is_none(kind) or not isinstance(target, ast.Name):
        return None
    return ast.copy_location(ast.AnnAssign(target, kind, item.value, 1), item)


def _is_super_init(node: ast.stmt) -> bool:
    return isinstance(node, ast.Expr) and _text(node.value).startswith(
        "super().__init__("
    )


def _is_text(node: ast.stmt) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)


def _add_to_init(node: ast.ClassDef, moved: list[ast.stmt]) -> None:
    """Run ``moved`` at the start of ``__init__``, after the base class."""
    if not moved:
        return
    found = [
        item
        for item in node.body
        if isinstance(item, ast.FunctionDef) and item.name == "__init__"
    ]
    if found:
        body = found[0].body
        at = 0
        while at < len(body) and (_is_text(body[at]) or _is_super_init(body[at])):
            at += 1
        body[at:at] = moved
        return
    arguments = ast.arguments([], [ast.arg("self")], None, [], [], None, [])
    made = ast.FunctionDef("__init__", arguments, moved, [], _none(node))
    node.body.append(ast.fix_missing_locations(ast.copy_location(made, node)))


def _record_names(tree: ast.Module) -> frozenset[str]:
    """Return the names that the module gives to ``@dataclass``."""
    found = {"dataclass", "dataclasses.dataclass"}
    for item in ast.walk(tree):
        if isinstance(item, ast.ImportFrom) and item.module == "dataclasses":
            found |= {a.asname or a.name for a in item.names if a.name == "dataclass"}
        elif isinstance(item, ast.Import):
            found |= {
                f"{a.asname}.dataclass"
                for a in item.names
                if a.name == "dataclasses" and a.asname
            }
    return frozenset(found)


def _is_dataclass(node: ast.ClassDef, known: _Known) -> bool:
    return any(
        _text(item.func if isinstance(item, ast.Call) else item) in known.records
        for item in node.decorator_list
    )


def _factory_value(node: ast.expr) -> ast.expr:
    """Return the value that ``field(default=...)`` gives, or ``node``."""
    if not isinstance(node, ast.Call) or _text(node.func) not in {
        "field",
        "dataclasses.field",
    }:
        return node
    if len(node.keywords) != 1:
        return node
    value = node.keywords[0].value
    if node.keywords[0].arg == "default":
        return value
    if isinstance(value, ast.Lambda):
        return value.body
    made = ast.Call(value, [], [])
    return ast.fix_missing_locations(ast.copy_location(made, node))


def _add_methods(node: ast.ClassDef, source: str) -> None:
    """Add the methods in ``source`` that the class does not define."""
    known = {item.name for item in node.body if isinstance(item, _Function)}
    for item in ast.parse(source).body:
        if isinstance(item, ast.FunctionDef) and item.name not in known:
            for part in ast.walk(item):
                _ = ast.copy_location(part, node)
            node.body.append(item)


def _complete_dataclass(node: ast.ClassDef) -> None:
    """Add the ``__repr__`` and ``__eq__`` that ``@dataclass`` makes."""
    names: list[str] = []
    for item in node.body:
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            names.append(item.target.id)
            if item.value is not None:
                item.value = _factory_value(item.value)
    shown = ", ".join(f"{name}={{self.{name}!r}}" for name in names)
    tests = "".join(
        f"    if self.{name} != that.{name}:\n        return False\n" for name in names
    )
    _add_methods(
        node,
        f"def __repr__(self) -> str:\n    return f'{node.name}({shown})'\n"
        f"def __eq__(self, other: object) -> bool:\n"
        f"    if not isinstance(other, {node.name}):\n        return False\n"
        f"    that = cast({node.name}, other)\n{tests}    return True\n",
    )


_ERRORS = frozenset(
    {"Exception", "BaseException", "ValueError", "RuntimeError", "KeyError"}
    | {
        "IndexError",
        "TypeError",
        "OSError",
        "AssertionError",
        "NotImplementedError",
        "GeneratorExit",
    }
)


def _super_forward_args(args: ast.arguments) -> str:
    parts: list[str] = []
    positional = args.posonlyargs + args.args
    parts.extend(item.arg for item in positional[1:])
    if args.vararg is not None:
        parts.append(f"*{args.vararg.arg}")
    parts.extend(f"{item.arg}={item.arg}" for item in args.kwonlyargs)
    if args.kwarg is not None:
        parts.append(f"**{args.kwarg.arg}")
    return ", ".join(parts)


def _add_constructor(
    node: ast.ClassDef, classes: dict[str, ast.ClassDef], imported: set[str]
) -> None:
    """Give a class the constructor of its base, as Python does."""
    if len(node.bases) != 1 or not isinstance(node.bases[0], ast.Name):
        return
    if any(isinstance(i, _Function) and i.name == "__init__" for i in node.body):
        return
    base = node.bases[0].id
    if base in _ERRORS and base not in imported and base not in classes:
        _add_methods(
            node,
            "def __init__(self, message: str = '') -> None:\n"
            "    super().__init__(message)\n",
        )
        return
    found = [
        item
        for item in getattr(classes.get(base), "body", [])
        if isinstance(item, ast.FunctionDef) and item.name == "__init__"
    ]
    if not found:
        return
    forward = _super_forward_args(found[0].args)
    if not forward:
        return
    made = ast.parse(
        f"def __init__(self) -> None:\n    super().__init__({forward})\n"
    ).body[0]
    if not isinstance(made, ast.FunctionDef):
        return
    made.args = copy.deepcopy(found[0].args)
    for part in ast.walk(made):
        _ = ast.copy_location(part, node)
    node.body.append(made)


def _iter_scope_nodes(root: ast.AST) -> Iterator[ast.AST]:
    """Yield AST nodes in ``root`` without entering nested defs or classes."""
    stack: list[ast.AST] = list(reversed(list(ast.iter_child_nodes(root))))
    while stack:
        node = stack.pop()
        if isinstance(node, _Function | ast.ClassDef):
            continue
        yield node
        stack.extend(reversed(list(ast.iter_child_nodes(node))))


def _alias_pairs(node: ast.AST) -> list[tuple[str, ast.expr]]:
    """Return ``(local_name, rhs)`` pairs bound by ``node``."""
    if isinstance(node, ast.Assign):
        return [
            (target.id, node.value)
            for target in node.targets
            if isinstance(target, ast.Name)
        ]
    if (
        isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.value is not None
    ):
        return [(node.target.id, node.value)]
    if isinstance(node, ast.NamedExpr):
        return [(node.target.id, node.value)]
    return []


def _scope_attr_aliases(nodes: list[ast.AST]) -> dict[str, set[str]]:
    """Map local variable names in one scope to aliased attribute names."""
    aliases: dict[str, set[str]] = {}
    copy_edges: list[tuple[str, str]] = []
    for node in nodes:
        for name, value in _alias_pairs(node):
            if isinstance(value, ast.Attribute):
                aliases.setdefault(name, set()).add(value.attr)
            elif isinstance(value, ast.Name):
                copy_edges.append((name, value.id))
    changed = True
    while changed:
        changed = False
        for dst, src in copy_edges:
            attrs = aliases.get(src)
            if not attrs:
                continue
            target_attrs = aliases.setdefault(dst, set())
            before = len(target_attrs)
            target_attrs.update(attrs)
            if len(target_attrs) > before:
                changed = True
    return aliases


def _record_grown(
    place: ast.expr, aliases: dict[str, set[str]], found: set[str]
) -> None:
    if isinstance(place, ast.Attribute):
        found.add(place.attr)
        return
    if isinstance(place, ast.Name) and place.id in aliases:
        found.update(aliases[place.id])


def _scan_grown_scope(nodes: list[ast.AST], found: set[str]) -> None:
    """Record grown attribute names from one scope into ``found``."""
    aliases = _scope_attr_aliases(nodes)
    for item in nodes:
        if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute):
            if item.func.attr in _GROW_CALLS:
                _record_grown(item.func.value, aliases, found)
            continue
        if isinstance(item, ast.AugAssign):
            _record_grown(item.target, aliases, found)
            continue
        if isinstance(item, ast.Delete):
            for target in item.targets:
                if isinstance(target, ast.Subscript):
                    _record_grown(target.value, aliases, found)
            continue
        if not isinstance(item, ast.Assign | ast.AnnAssign):
            continue
        if isinstance(item, ast.Assign):
            for target in item.targets:
                if isinstance(target, ast.Subscript) and isinstance(
                    target.slice, ast.Slice
                ):
                    _record_grown(target.value, aliases, found)
        if item.value is None or not _is_empty_container(item.value):
            continue
        first = item.targets[0] if isinstance(item, ast.Assign) else item.target
        if isinstance(first, ast.Attribute):
            found.add(first.attr)


def _grown_fields(tree: ast.Module) -> set[str]:
    """Return the attribute names that the module uses as a growing list."""
    found: set[str] = set()
    scopes: list[ast.AST] = [tree]
    scopes.extend(
        node for node in ast.walk(tree) if isinstance(node, _Function | ast.ClassDef)
    )
    for scope in scopes:
        _scan_grown_scope(list(_iter_scope_nodes(scope)), found)
    return found


def _mark_grown(node: ast.ClassDef, grown: set[str]) -> None:
    """Write ``$grown[T]`` for ``list[T]`` on each field in ``grown``."""
    for item in node.body:
        if not isinstance(item, ast.AnnAssign) or not isinstance(item.target, ast.Name):
            continue
        held = item.annotation
        empty = item.value is not None and _is_empty_container(item.value)
        if not isinstance(held, ast.Subscript) or _text(held.value) != "list":
            continue
        if empty or item.target.id in grown:
            item.annotation = _subscript(GROWN_LIST, [held.slice], held)


def _method_returns(node: ast.ClassDef) -> dict[str, ast.expr]:
    return {
        item.name: item.returns
        for item in node.body
        if isinstance(item, _Function) and item.returns is not None
    }


def _infer_class(node: ast.ClassDef, known: _Known) -> None:
    names = {**known.names, "self": _named(node.name, node)}
    own = _Known(known.returns, known.classes, names)
    own.class_methods = known.class_methods
    record = _is_dataclass(node, known)
    if record:
        _complete_dataclass(node)
    else:
        _add_to_init(node, _class_values(node, known))
    own.fields = _declared_fields(node)
    own.methods = _method_returns(node)
    for _pass in range(2):
        for item in node.body:
            if isinstance(item, _Function):
                _write_return(item, own)
        own.methods = _method_returns(node)
        known.class_methods[node.name] = dict(own.methods)
        for item in node.body:
            if not isinstance(item, _Function) or method_kind(item) != "property":
                continue
            if item.name in own.methods:
                own.fields[item.name] = own.methods[item.name]
        if not record:
            _infer_fields(node, own)


def _imported_classes(tree: ast.Module) -> set[str]:
    """Return the imported names that look like classes."""
    return {
        alias.asname or alias.name
        for item in ast.walk(tree)
        if isinstance(item, ast.ImportFrom)
        for alias in item.names
        if (alias.asname or alias.name)[:1].isupper()
        and not (alias.asname or alias.name).isupper()
    }


_GLOBAL_NAMES_ATTR = "_py2apk_global_names"


def get_global_names(tree: ast.Module) -> frozenset[str]:
    """Return names declared ``global`` anywhere in ``tree`` (set by pass 1)."""
    return getattr(tree, _GLOBAL_NAMES_ATTR, frozenset())


def clear_global_names(tree: ast.Module) -> None:
    """Clear collected ``global`` names on ``tree`` after pass-2 lowering."""
    setattr(tree, _GLOBAL_NAMES_ATTR, frozenset())


def _collect_global_names(tree: ast.Module) -> frozenset[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Global):
            names.update(node.names)
    return frozenset(names)


def infer_types(tree: ast.Module) -> ast.Module:
    """Return ``tree`` with the annotations that its values make clear."""
    setattr(tree, _GLOBAL_NAMES_ATTR, _collect_global_names(tree))
    known = _Known(classes=_imported_classes(tree), records=_record_names(tree))
    known.classes |= {item.name for item in tree.body if isinstance(item, ast.ClassDef)}
    known.class_methods = {
        item.name: _method_returns(item)
        for item in tree.body
        if isinstance(item, ast.ClassDef)
    }
    for index, item in enumerate(tree.body):
        if not isinstance(item, ast.Assign) or not is_constant_value(item.value):
            continue
        constant = _annotated(item, known)
        if constant is not None:
            tree.body[index] = constant
    known.names = {
        item.target.id: item.annotation
        for item in tree.body
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)
    }
    functions = [item for item in tree.body if isinstance(item, _Function)]
    for _pass in range(2):
        for item in functions:
            _write_return(item, known)
        known.returns = {
            item.name: item.returns for item in functions if item.returns is not None
        }
    classes = {item.name: item for item in tree.body if isinstance(item, ast.ClassDef)}
    imported = {
        alias.asname or alias.name
        for item in ast.walk(tree)
        if isinstance(item, ast.ImportFrom)
        for alias in item.names
    }
    grown = _grown_fields(tree)
    for item in classes.values():
        _infer_class(item, known)
        _add_constructor(item, classes, imported)
        _mark_grown(item, grown)
    return tree


def build_known(
    tree: ast.Module, enclosing_class: ast.ClassDef | None = None
) -> _Known:
    """Build a module-level ``_Known`` table for pass-2 type queries."""
    known = _Known(classes=_imported_classes(tree), records=_record_names(tree))
    known.classes |= {item.name for item in tree.body if isinstance(item, ast.ClassDef)}
    known.class_methods = {
        item.name: _method_returns(item)
        for item in tree.body
        if isinstance(item, ast.ClassDef)
    }
    known.names = {
        item.target.id: item.annotation
        for item in tree.body
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)
    }
    known.returns = {
        item.name: item.returns
        for item in tree.body
        if isinstance(item, _Function) and item.returns is not None
    }
    if enclosing_class is not None:
        known.names = {
            **known.names,
            "self": _named(enclosing_class.name, enclosing_class),
        }
        known.fields = _declared_fields(enclosing_class)
        known.methods = _method_returns(enclosing_class)
        known.class_methods[enclosing_class.name] = dict(known.methods)
    return known


def local_types_of(
    node: _Function, known: _Known, outer: _Types | None = None
) -> _Types:
    """Return inferred local types for ``node`` given ``known`` and ``outer``."""
    return _local_types(node, known, outer)


def expr_type_of(
    node: ast.expr, known: _Known, local: _Types
) -> ast.expr | None:
    """Return the inferred type expression of ``node``, or ``None``."""
    return _Reader(known, local).type_of(node)


def iter_elem_type_of(
    node: ast.expr, known: _Known, local: _Types
) -> ast.expr | None:
    """Return the inferred element type yielded by iterating ``node``."""
    return _Reader(known, local).iter_element_type(node)


def infer_function_return(
    node: _Function, known: _Known, outer: _Types | None = None
) -> ast.expr | None:
    """Return the inferred return type of ``node`` without mutating it."""
    if node.returns is not None:
        return node.returns
    types = _local_types(node, known, outer)
    values: list[ast.expr | None] = []
    for item in _own_nodes(node.body):
        if isinstance(item, ast.Yield | ast.YieldFrom):
            return None
        if isinstance(item, ast.Return):
            values.append(item.value)
    if all(value is None for value in values) or node.name == "__init__":
        return _none(node)
    reader = _Reader(known, types)
    kinds = [
        _none(node) if value is None else reader.type_of(value) for value in values
    ]
    result = _join_all(kinds)
    return None if result is None or _is_none(result) else result
