"""Write the types that a source file leaves out.

The indexer and the compiler both run this pass on the syntax tree, so they
read the same annotations. A type is written only when the source gives one
answer. In all other cases the tree does not change, and the compiler asks
for the annotation.
"""

from __future__ import annotations

import ast
import copy
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeVar

from Py2APK.compiler_j.generic import (
    GROWN_LIST,
    _is_empty_container,
    is_constant_value,
)
from Py2APK.compiler_j.types import ORDER_METHODS, _fits_int, _NodeError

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
_NUMBERS = ("int", "long", "float")
_SET_NAMES = ("set", "frozenset")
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
    modules: set[str] = field(default_factory=set)
    orderings: frozenset[str] = frozenset()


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
    kinds = {_text(left), _text(right)}
    if kinds <= set(_NUMBERS):
        if "long" in kinds:
            return _named("double" if "float" in kinds else "long", left)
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
        if isinstance(node, ast.Await):
            return self._await(node)
        method = getattr(self, f"_{type(node).__name__.lower()}", None)
        return None if method is None else method(node)

    def _constant(self, node: ast.Constant) -> ast.expr | None:
        if node.value is None:
            return _none(node)
        if isinstance(node.value, int) and not _fits_int(node.value):
            return _named("long", node)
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
            wide = "long" in {_text(left), _text(right)}
            return _named("double" if wide else "float", node)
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
            return self._set_binop(node)
        return None

    def _set_binop(self, node: ast.BinOp) -> ast.expr | None:
        """Return the type of a set operator. ``d.keys()`` accepts any items."""
        sides = (node.left, node.right)
        if any(self._keys_item(side) is not None for side in sides):
            left, right = (self.iter_element_type(side) for side in sides)
        else:
            left, right = (_set_parts(self.type_of(side)) for side in sides)
        if _is_empty_container(node.left):
            left = right
        if _is_empty_container(node.right):
            right = left
        if left is None or right is None:
            return None
        joins = isinstance(node.op, ast.BitOr | ast.BitXor)
        if joins and _text(left) != _text(right):
            left = _named("object", node)
        kept = _subscript_parts(self.type_of(node.left) or node.left)
        frozen = kept is not None and kept[0] == "frozenset"
        return _subscript("frozenset" if frozen else "set", [left], node)

    def _keys_item(self, node: ast.expr) -> ast.expr | None:
        """Return the type of a key when ``node`` is ``d.keys()``."""
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            return None
        return self._iter_call_element(node) if node.func.attr == "keys" else None

    def _set_call(self, node: ast.Call, func: ast.Attribute) -> ast.expr | None:
        """Return the type of ``s.pop()``, ``s.isdisjoint(x)``, or ``d.popitem()``."""
        receiver = self.type_of(func.value)
        item = _set_parts(receiver)
        known = item is not None or self._keys_item(func.value) is not None
        if func.attr == "isdisjoint" and known:
            return _named("bool", node)
        if func.attr == "pop" and not node.args:
            return item
        pair = _dict_parts(receiver)
        if func.attr != "popitem" or pair is None:
            return None
        return _subscript("tuple", list(pair), node)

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
        if head in {"list", GROWN_LIST, *_SET_NAMES, "Iterator", "Iterable", "Sequence"}:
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
        if _text(func) == "asyncio.run" and len(node.args) == 1:
            return self.type_of(node.args[0])
        if self._is_module_class(func):
            return func
        found = self._set_call(node, func)
        if found is not None:
            return found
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

    def _is_module_class(self, node: ast.Attribute) -> bool:
        """Return whether ``node`` is ``module.Name``, with the name of a class."""
        return (
            isinstance(node.value, ast.Name)
            and node.value.id in self.known.modules
            and node.value.id not in self.local
            and _looks_like_class(node.attr)
        )

    def _callable_return_type(self, target: ast.expr) -> ast.expr | None:
        if isinstance(target, ast.Name):
            if target.id in self.known.returns:
                return self.known.returns[target.id]
            if target.id in self.known.classes:
                return _named(target.id, target)
            result = _BUILTIN_RESULTS.get(target.id)
            if result is not None:
                return _named(result, target)
        elif (
            isinstance(target, ast.Attribute)
            and isinstance(target.value, ast.Name)
            and target.value.id == "self"
        ):
            return self.known.methods.get(target.attr)
        elif isinstance(target, ast.Lambda):
            return self.type_of(target.body)
        kind = self.type_of(target)
        if kind is None:
            return None
        parts = _subscript_parts(kind)
        if parts is not None and parts[0] == "Callable" and len(parts[1]) == 2:
            return parts[1][1]
        return None

    def _call_builtin_or_name(self, node: ast.Call, func: ast.Name) -> ast.expr | None:
        name = func.id
        shadowed = (
            name in self.local
            or name in self.known.returns
            or name in self.known.classes
        )
        if (
            not shadowed
            and name == "next"
            and 1 <= len(node.args) <= 2
            and not node.keywords
            and not any(isinstance(arg, ast.Starred) for arg in node.args)
        ):
            elem = self.iter_element_type(node.args[0])
            if len(node.args) == 2:
                return _join(elem, self.type_of(node.args[1]))
            return elem
        if (
            not shadowed
            and name == "iter"
            and 1 <= len(node.args) <= 2
            and not node.keywords
            and not any(isinstance(arg, ast.Starred) for arg in node.args)
        ):
            if len(node.args) == 1:
                elem = self.iter_element_type(node.args[0])
                return None if elem is None else _subscript("Iterator", [elem], node)
            elem = self._callable_return_type(node.args[0])
            if elem is None:
                elem = self.type_of(node.args[1])
            return None if elem is None else _subscript("Iterator", [elem], node)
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
        if name in _SET_NAMES and len(node.args) == 1:
            elem = self.iter_element_type(node.args[0])
            return None if elem is None else _subscript(name, [elem], node)
        if name == "sum" and 1 <= len(node.args) <= 2:
            elem = self.iter_element_type(node.args[0])
            if len(node.args) == 2:
                return _join(elem, self.type_of(node.args[1]))
            return elem
        if name == "abs" and len(node.args) == 1:
            return self.type_of(node.args[0])
        if name == "pow" and len(node.args) == 3:
            return self.type_of(node.args[2])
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
    if parts is None or parts[0] not in _SET_NAMES or len(parts[1]) != 1:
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
            raise _NodeError(
                node.args.vararg,
                f"parameter '*{node.args.vararg.arg}' requires a type annotation",
            )
        types[node.args.vararg.arg] = _subscript(
            "tuple",
            [node.args.vararg.annotation, ast.Constant(Ellipsis)],
            node.args.vararg,
        )
    if node.args.kwarg is not None:
        if node.args.kwarg.annotation is None:
            raise _NodeError(
                node.args.kwarg,
                f"parameter '**{node.args.kwarg.arg}' requires a type annotation",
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


def _declared_fields(node: ast.ClassDef | ast.Module) -> _Types:
    """Return the annotated names of a class or of a module."""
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


def _linked_self_fields(methods: list[_Function]) -> dict[str, set[str]]:
    """Return undirected alias groups among ``self.<attr>`` fields in ``methods``."""
    adj: dict[str, set[str]] = {}
    for method in methods:
        graph = _scope_alias_graph(list(_own_nodes(method.body)))
        for left, right in _attr_links_from_graph(graph):
            adj.setdefault(left, set()).add(right)
            adj.setdefault(right, set()).add(left)
    groups: dict[str, set[str]] = {}
    for attr in adj:
        if attr in groups:
            continue
        comp = _connected_nodes(adj, attr)
        for member in comp:
            groups[member] = comp
    return groups


def _filled_type(
    name: str, value: ast.expr, methods: list[_Function], known: _Known
) -> ast.expr | None:
    """Return the type of ``self.name = []`` from the values that fill it."""
    linked = _linked_self_fields(methods).get(name, {name})
    places = {f"self.{attr}" for attr in linked}
    items: list[ast.expr | None] = []
    keys: list[ast.expr | None] = []
    kind = "list" if isinstance(value, ast.List) else "dict"
    for method in methods:
        nodes = list(_own_nodes(method.body))
        graph = _scope_alias_graph(nodes)
        method_places = set(places)
        for attr in linked:
            for tag, ident in _connected_nodes(graph, ("attr", attr)):
                if tag == "name":
                    method_places.add(ident)
        reader = _Reader(known, _local_types(method, known))
        for item in nodes:
            if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute):
                if _text(item.func.value) not in method_places or not item.args:
                    continue
                if item.func.attr in {"append", "insert", "add"}:
                    items.append(reader.type_of(item.args[-1]))
                    kind = "set" if item.func.attr == "add" else kind
            if not isinstance(item, ast.Assign):
                continue
            for target in item.targets:
                if (
                    isinstance(target, ast.Subscript)
                    and _text(target.value) in method_places
                ):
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


def _has_true_option(node: ast.ClassDef, name: str) -> bool:
    """Return whether a decorator of ``node`` has ``name=True``."""
    return any(
        keyword.arg == name
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is True
        for item in node.decorator_list
        if isinstance(item, ast.Call)
        for keyword in item.keywords
    )


def _add_field_order(node: ast.ClassDef, names: list[str]) -> None:
    """Add the methods of ``@dataclass(order=True)``. They compare a tuple."""
    signs = dict(zip(ORDER_METHODS, ("<", "<=", ">", ">="), strict=True))
    if not names:
        return
    sides = ["(" + "".join(f"{it}.{n}, " for n in names) + ")" for it in ("self", "that")]
    for method, sign in signs.items():
        _add_methods(
            node,
            f"def {method}(self, other: object) -> bool | None:\n"
            f"    if not isinstance(other, {node.name}):\n        return None\n"
            f"    that = cast({node.name}, other)\n"
            f"    return {sides[0]} {sign} {sides[1]}\n",
        )


class _OnNotImplemented(ast.NodeTransformer):
    """Write ``value`` for ``NotImplemented``, and record that there was one."""

    def __init__(self, value: str) -> None:
        self.value = value
        self.found = False

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id != "NotImplemented":
            return node
        self.found = True
        made = ast.parse(self.value, mode="eval").body
        for part in ast.walk(made):
            _ = ast.copy_location(part, node)
        return made


def _lower_not_implemented(node: ast.ClassDef) -> None:
    """Return ``None`` for ``NotImplemented`` in the order methods.

    The runtime then tries the other operand. ``__eq__`` compares the identity.
    """
    for item in node.body:
        if not isinstance(item, ast.FunctionDef) or len(item.args.args) != 2:
            continue
        if item.name not in {*ORDER_METHODS, "__eq__"}:
            continue
        same = " is ".join(argument.arg for argument in item.args.args)
        writer = _OnNotImplemented(same if item.name == "__eq__" else "None")
        item.body = [writer.visit(part) for part in item.body]
        if writer.found and item.name != "__eq__":
            item.returns = _optional(_named("bool", item))


_DERIVED_ORDER = {
    "__lt__": {
        "__gt__": "not found and self != other",
        "__le__": "found or self == other",
        "__ge__": "not found",
    },
    "__le__": {
        "__ge__": "not found or self == other",
        "__lt__": "found and self != other",
        "__gt__": "not found",
    },
    "__gt__": {
        "__lt__": "not found and self != other",
        "__ge__": "found or self == other",
        "__le__": "not found",
    },
    "__ge__": {
        "__le__": "not found or self == other",
        "__gt__": "found and self != other",
        "__lt__": "not found",
    },
}
"""What ``functools.total_ordering`` writes for each method that a class has."""


def _complete_ordering(node: ast.ClassDef, known: _Known) -> None:
    """Add the methods of ``functools.total_ordering``, and drop the decorator."""
    kept = [item for item in node.decorator_list if _text(item) not in known.orderings]
    if len(kept) == len(node.decorator_list):
        return
    node.decorator_list = kept
    own = {item.name: item for item in node.body if isinstance(item, ast.FunctionDef)}
    roots = [name for name in _DERIVED_ORDER if name in own]
    if not roots or len(own[roots[0]].args.args) != 2:
        raise _NodeError(node, "total_ordering needs one of <, <=, >, and >=")
    root = own[roots[0]]
    accepted = root.args.args[1].annotation or _named("object", root)
    tests = root.returns is not None and _text(root.returns) != "bool"
    result = "bool | None" if tests else "bool"
    none = "    if found is None:\n        return None\n" if tests else ""
    for name, value in _DERIVED_ORDER[root.name].items():
        _add_methods(
            node,
            f"def {name}(self, other: {_text(accepted)}) -> {result}:\n"
            f"    found = self.{root.name}(other)\n{none}    return {value}\n",
        )


def _ordering_names(tree: ast.Module) -> frozenset[str]:
    """Return the names that the module gives to ``functools.total_ordering``."""
    return frozenset(
        f"{alias.asname or alias.name}.total_ordering"
        if isinstance(item, ast.Import)
        else alias.asname or alias.name
        for item in ast.walk(tree)
        if isinstance(item, ast.Import | ast.ImportFrom)
        for alias in item.names
        if (alias.name if isinstance(item, ast.Import) else item.module)
        == "functools"
        and (isinstance(item, ast.Import) or alias.name == "total_ordering")
    )


def _complete_dataclass(node: ast.ClassDef) -> None:
    """Add the methods that ``@dataclass`` makes."""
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
    if _has_true_option(node, "order"):
        _add_field_order(node, names)


_ERRORS = frozenset(
    {
        "Exception",
        "BaseException",
        "LookupError",
        "OverflowError",
        "ValueError",
        "RuntimeError",
        "KeyError",
        "IndexError",
        "TypeError",
        "OSError",
        "AssertionError",
        "NotImplementedError",
        "GeneratorExit",
        "ExceptionGroup",
        "EOFError",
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
        if base == "KeyError":
            _add_methods(
                node,
                "def __init__(self, *args: object) -> None:\n"
                "    super().__init__(*args)\n",
            )
            return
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


_AliasKey = tuple[str, str]


def _expr_alias_keys(expr: ast.expr) -> list[_AliasKey]:
    """Return ``("name", id)`` / ``("attr", attr)`` keys referenced by ``expr``."""
    if isinstance(expr, ast.Name):
        return [("name", expr.id)]
    if isinstance(expr, ast.Attribute):
        return [("attr", expr.attr)]
    if isinstance(expr, ast.NamedExpr):
        return [("name", expr.target.id), *_expr_alias_keys(expr.value)]
    return []


def _link_keys(graph: dict[_AliasKey, set[_AliasKey]], keys: list[_AliasKey]) -> None:
    if len(keys) < 2:
        return
    first = keys[0]
    for other in keys[1:]:
        if other == first:
            continue
        graph.setdefault(first, set()).add(other)
        graph.setdefault(other, set()).add(first)


def _scope_alias_graph(nodes: list[ast.AST]) -> dict[_AliasKey, set[_AliasKey]]:
    """Build an undirected alias graph between locals and attributes in one scope."""
    graph: dict[_AliasKey, set[_AliasKey]] = {}
    for node in nodes:
        if isinstance(node, ast.Assign):
            keys: list[_AliasKey] = []
            for target in node.targets:
                keys.extend(_expr_alias_keys(target))
            keys.extend(_expr_alias_keys(node.value))
            _link_keys(graph, keys)
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            keys = _expr_alias_keys(node.target) + _expr_alias_keys(node.value)
            _link_keys(graph, keys)
        elif isinstance(node, ast.NamedExpr):
            keys = [("name", node.target.id), *_expr_alias_keys(node.value)]
            _link_keys(graph, keys)
    return graph


_T = TypeVar("_T")


def _connected_nodes(adj: dict[_T, set[_T]], start: _T) -> set[_T]:
    seen: set[_T] = {start}
    stack: list[_T] = [start]
    while stack:
        current = stack.pop()
        for neighbor in adj.get(current, ()):
            if neighbor in seen:
                continue
            seen.add(neighbor)
            stack.append(neighbor)
    return seen


def _attr_links_from_graph(
    graph: dict[_AliasKey, set[_AliasKey]],
) -> list[tuple[str, str]]:
    """Return pairs of attribute names connected in ``graph``."""
    visited: set[_AliasKey] = set()
    links: list[tuple[str, str]] = []
    for key in graph:
        if key in visited:
            continue
        comp = _connected_nodes(graph, key)
        visited.update(comp)
        attrs = sorted(ident for tag, ident in comp if tag == "attr")
        if len(attrs) < 2:
            continue
        first = attrs[0]
        links.extend((first, other) for other in attrs[1:])
    return links


def _record_grown(
    place: ast.expr,
    graph: dict[_AliasKey, set[_AliasKey]],
    found: set[str],
) -> None:
    start: _AliasKey | None = None
    if isinstance(place, ast.Attribute):
        found.add(place.attr)
        start = ("attr", place.attr)
    elif isinstance(place, ast.Name):
        start = ("name", place.id)
    if start is None or start not in graph:
        return
    for tag, ident in _connected_nodes(graph, start):
        if tag == "attr":
            found.add(ident)


def _scan_grown_scope(
    nodes: list[ast.AST],
    found: set[str],
    attr_links: list[tuple[str, str]],
    list_params: set[str] | None = None,
) -> None:
    """Record grown attribute names and field links from one scope."""
    graph = _scope_alias_graph(nodes)
    attr_links.extend(_attr_links_from_graph(graph))
    if list_params:
        for param in list_params:
            start: _AliasKey = ("name", param)
            if start not in graph:
                continue
            for tag, ident in _connected_nodes(graph, start):
                if tag == "attr":
                    found.add(ident)
    for item in nodes:
        if isinstance(item, ast.Call) and isinstance(item.func, ast.Attribute):
            if item.func.attr in _GROW_CALLS:
                _record_grown(item.func.value, graph, found)
            continue
        if isinstance(item, ast.AugAssign):
            _record_grown(item.target, graph, found)
            continue
        if isinstance(item, ast.Delete):
            for target in item.targets:
                if isinstance(target, ast.Subscript):
                    _record_grown(target.value, graph, found)
            continue
        if not isinstance(item, ast.Assign | ast.AnnAssign):
            continue
        if isinstance(item, ast.Assign):
            for target in item.targets:
                if isinstance(target, ast.Subscript) and isinstance(
                    target.slice, ast.Slice
                ):
                    _record_grown(target.value, graph, found)
        if item.value is None or not _is_empty_container(item.value):
            continue
        targets = item.targets if isinstance(item, ast.Assign) else [item.target]
        for target in targets:
            if isinstance(target, ast.Attribute):
                _record_grown(target, graph, found)


def _scope_list_params(scope: ast.AST) -> set[str]:
    if not isinstance(scope, _Function):
        return set()
    args = scope.args.posonlyargs + scope.args.args + scope.args.kwonlyargs
    return {
        arg.arg
        for arg in args
        if _is_list_annotation(arg.annotation)
    }


def _grown_fields(tree: ast.Module) -> set[str]:
    """Return the attribute names that the module uses as a growing list."""
    found: set[str] = set()
    attr_links: list[tuple[str, str]] = []
    scopes: list[ast.AST] = [tree]
    scopes.extend(
        node for node in ast.walk(tree) if isinstance(node, _Function | ast.ClassDef)
    )
    for scope in scopes:
        _scan_grown_scope(
            list(_iter_scope_nodes(scope)),
            found,
            attr_links,
            _scope_list_params(scope),
        )
    changed = True
    while changed:
        changed = False
        for left, right in attr_links:
            if left in found and right not in found:
                found.add(right)
                changed = True
            elif right in found and left not in found:
                found.add(left)
                changed = True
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
    own = _Known(known.returns, known.classes, names, modules=known.modules)
    own.class_methods = known.class_methods
    _lower_not_implemented(node)
    _complete_ordering(node, known)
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


def _looks_like_class(name: str) -> bool:
    return name[:1].isupper() and not name.isupper()


def _imported(
    tree: ast.Module, kind: type[ast.Import | ast.ImportFrom]
) -> set[str]:
    """Return the names that the ``kind`` of import statement gives."""
    imports = (item for item in ast.walk(tree) if isinstance(item, kind))
    return {alias.asname or alias.name for item in imports for alias in item.names}


def _start_known(tree: ast.Module) -> _Known:
    """Return the classes and the modules that ``tree`` names."""
    classes = set(filter(_looks_like_class, _imported(tree, ast.ImportFrom)))
    known = _Known(classes=classes, records=_record_names(tree))
    known.modules = {name for name in _imported(tree, ast.Import) if "." not in name}
    known.orderings = _ordering_names(tree)
    known.classes |= {item.name for item in tree.body if isinstance(item, ast.ClassDef)}
    known.class_methods = {
        item.name: _method_returns(item)
        for item in tree.body
        if isinstance(item, ast.ClassDef)
    }
    return known


def _annotate_module(tree: ast.Module, known: _Known, *, literal: bool) -> None:
    """Annotate the module assignments. A later one can use an earlier one."""
    for index, item in enumerate(tree.body):
        if not isinstance(item, ast.Assign):
            continue
        if literal and not is_constant_value(item.value):
            continue
        found = _annotated(item, known)
        if found is None:
            continue
        tree.body[index] = found
        if not literal:
            known.names = _declared_fields(tree)
    known.names = _declared_fields(tree)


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
    known = _start_known(tree)
    _annotate_module(tree, known, literal=True)
    functions = [item for item in tree.body if isinstance(item, _Function)]
    for _pass in range(2):
        for item in functions:
            _write_return(item, known)
        known.returns = {
            item.name: item.returns for item in functions if item.returns is not None
        }
        _annotate_module(tree, known, literal=False)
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
    compute_promoted_list_params(tree)
    return tree


_PROMOTED_LIST_PARAMS_ATTR = "_py2apk_promoted_list_params"
_PROMOTED_LIST_RETURN_ATTR = "_py2apk_promoted_list_return"


@dataclass(frozen=True)
class PromotedListParams:
    """Computed ``$grown[T]`` promotion results for functions and methods."""

    params: dict[tuple[str, str], frozenset[str]] = field(default_factory=dict)
    returns: frozenset[tuple[str, str]] = frozenset()
    grown_fields: dict[str, frozenset[str]] = field(default_factory=dict)


def _is_list_annotation(ann: ast.expr | None) -> bool:
    if not isinstance(ann, ast.Subscript) or not isinstance(ann.value, ast.Name):
        return False
    return ann.value.id in {"list", GROWN_LIST}


def _is_grown_annotation(ann: ast.expr | None) -> bool:
    if not isinstance(ann, ast.Subscript) or not isinstance(ann.value, ast.Name):
        return False
    return ann.value.id == GROWN_LIST


def _is_callable_annotation(ann: ast.expr | None) -> bool:
    if isinstance(ann, ast.Name):
        return ann.id == "Callable"
    return (
        isinstance(ann, ast.Subscript)
        and isinstance(ann.value, ast.Name)
        and ann.value.id == "Callable"
    )


def promote_list_annotation(annotation: ast.expr) -> ast.expr:
    """Return ``$grown[T]`` when ``annotation`` is ``list[T]``, else unchanged."""
    if (
        isinstance(annotation, ast.Subscript)
        and isinstance(annotation.value, ast.Name)
        and annotation.value.id == "list"
    ):
        return _subscript(GROWN_LIST, [annotation.slice], annotation)
    return annotation


def promoted_list_params_of(node: _Function) -> frozenset[str]:
    """Return the promoted ``list[T]`` parameter names attached to ``node``."""
    return getattr(node, _PROMOTED_LIST_PARAMS_ATTR, frozenset())


def has_promoted_list_return(node: _Function) -> bool:
    """Return whether ``node``'s ``list[T]`` return is promoted to ``$grown[T]``."""
    return bool(getattr(node, _PROMOTED_LIST_RETURN_ATTR, False))


def _regular_param_args(node: _Function, *, has_self: bool) -> list[ast.arg]:
    positional = list(node.args.posonlyargs) + list(node.args.args)
    if has_self and positional:
        positional = positional[1:]
    return positional + list(node.args.kwonlyargs)


def _is_main_entry(node: _Function, regular: list[ast.arg], *, has_self: bool) -> bool:
    if has_self or node.name != "main" or len(regular) != 1:
        return False
    ann = regular[0].annotation
    return ann is not None and _text(ann) == "list[str]"


def _leaf_exprs(expr: ast.expr) -> list[ast.expr]:
    if isinstance(expr, ast.IfExp):
        return _leaf_exprs(expr.body) + _leaf_exprs(expr.orelse)
    if isinstance(expr, ast.NamedExpr):
        return _leaf_exprs(expr.value)
    return [expr]


def _captured_names(body: list[ast.stmt], candidates: set[str]) -> set[str]:
    if not candidates:
        return set()
    captured: set[str] = set()
    for node in _own_nodes(body):
        if not isinstance(node, _Function | ast.Lambda):
            continue
        inner_params = {
            arg.arg
            for arg in (
                list(node.args.posonlyargs)
                + list(node.args.args)
                + list(node.args.kwonlyargs)
            )
        }
        if node.args.vararg is not None:
            inner_params.add(node.args.vararg.arg)
        if node.args.kwarg is not None:
            inner_params.add(node.args.kwarg.arg)
        for child in ast.walk(node):
            if (
                isinstance(child, ast.Name)
                and child.id in candidates
                and child.id not in inner_params
            ):
                captured.add(child.id)
    return captured


def _callee_label(func: ast.expr) -> str:
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return _text(func)
    return ""


@dataclass
class _FunctionListFacts:
    param_names: tuple[str, ...]
    list_params: dict[str, int]
    direct_promoted: set[str]
    call_edges: list[tuple[str, ast.expr, int | str]]
    return_calls: list[ast.expr]
    stored_fields: set[str]
    returns_param: bool
    has_list_return: bool
    is_main: bool
    local_types: dict[str, str]


def _annotation_class_name(ann: ast.expr | None) -> str | None:
    if isinstance(ann, ast.Name):
        return ann.id
    if isinstance(ann, ast.Attribute):
        return _text(ann)
    return None


def _scan_list_call(
    item: ast.Call,
    list_params: dict[str, int],
    callable_vars: set[str],
    direct: set[str],
    call_edges: list[tuple[str, ast.expr, int | str]],
) -> None:
    if (
        isinstance(item.func, ast.Attribute)
        and item.func.attr in _GROW_CALLS
        and isinstance(item.func.value, ast.Name)
        and item.func.value.id in list_params
    ):
        direct.add(item.func.value.id)
    if not list_params:
        return
    is_callable_var = (
        isinstance(item.func, ast.Name) and item.func.id in callable_vars
    )
    for index, arg in enumerate(item.args):
        if isinstance(arg, ast.Name) and arg.id in list_params:
            if is_callable_var:
                direct.add(arg.id)
            else:
                call_edges.append((arg.id, item.func, index))
    for kw in item.keywords:
        if (
            kw.arg is not None
            and isinstance(kw.value, ast.Name)
            and kw.value.id in list_params
        ):
            if is_callable_var:
                direct.add(kw.value.id)
            else:
                call_edges.append((kw.value.id, item.func, kw.arg))


def _scan_list_compare(
    item: ast.Compare, list_params: dict[str, int], direct: set[str]
) -> None:
    left = item.left
    for op, right in zip(item.ops, item.comparators, strict=True):
        if isinstance(op, ast.Is | ast.IsNot) and not (
            _is_none(left) or _is_none(right)
        ):
            if isinstance(left, ast.Name) and left.id in list_params:
                direct.add(left.id)
            if isinstance(right, ast.Name) and right.id in list_params:
                direct.add(right.id)
        left = right


def _scan_list_assign(
    item: ast.Assign,
    list_params: dict[str, int],
    local_types: dict[str, str],
    direct: set[str],
    stored_fields: set[str],
) -> None:
    for target in item.targets:
        if (
            isinstance(target, ast.Name)
            and isinstance(item.value, ast.Call)
            and isinstance(item.value.func, ast.Name)
        ):
            local_types.setdefault(target.id, item.value.func.id)
        if (
            isinstance(target, ast.Subscript)
            and isinstance(target.value, ast.Name)
            and target.value.id in list_params
        ):
            direct.add(target.value.id)
    if list_params:
        _check_assign_list_param(
            item.targets, item.value, list_params, direct, stored_fields
        )


def _scan_list_item(
    item: ast.AST,
    *,
    list_params: dict[str, int],
    callable_vars: set[str],
    local_types: dict[str, str],
    direct: set[str],
    stored_fields: set[str],
    call_edges: list[tuple[str, ast.expr, int | str]],
    return_calls: list[ast.expr],
    has_list_return: bool,
) -> bool:
    if isinstance(item, ast.AnnAssign):
        if isinstance(item.target, ast.Name):
            if _is_callable_annotation(item.annotation):
                callable_vars.add(item.target.id)
            cls_name = _annotation_class_name(item.annotation)
            if cls_name is not None:
                local_types[item.target.id] = cls_name
        if item.value is not None and list_params:
            _check_assign_list_param(
                [item.target], item.value, list_params, direct, stored_fields
            )
        return False
    if isinstance(item, ast.Assign):
        _scan_list_assign(item, list_params, local_types, direct, stored_fields)
        return False
    if isinstance(item, ast.NamedExpr) and list_params:
        _check_assign_list_param(
            [item.target], item.value, list_params, direct, stored_fields
        )
        return False
    if isinstance(item, ast.AugAssign) and list_params:
        if isinstance(item.target, ast.Name) and item.target.id in list_params:
            direct.add(item.target.id)
        elif (
            isinstance(item.target, ast.Subscript)
            and isinstance(item.target.value, ast.Name)
            and item.target.value.id in list_params
        ):
            direct.add(item.target.value.id)
        return False
    if isinstance(item, ast.Delete) and list_params:
        for target in item.targets:
            if (
                isinstance(target, ast.Subscript)
                and isinstance(target.value, ast.Name)
                and target.value.id in list_params
            ):
                direct.add(target.value.id)
        return False
    if isinstance(item, ast.Compare) and list_params:
        _scan_list_compare(item, list_params, direct)
        return False
    if isinstance(item, ast.Return) and item.value is not None:
        returns_param = False
        for leaf in _leaf_exprs(item.value):
            if isinstance(leaf, ast.Name) and leaf.id in list_params:
                direct.add(leaf.id)
                returns_param = True
            elif isinstance(leaf, ast.Call) and has_list_return:
                return_calls.append(leaf.func)
        return returns_param
    if isinstance(item, ast.Call):
        _scan_list_call(item, list_params, callable_vars, direct, call_edges)
    return False


def _analyze_function_lists(
    node: _Function, *, has_self: bool
) -> _FunctionListFacts:
    regular = _regular_param_args(node, has_self=has_self)
    param_names = tuple(arg.arg for arg in regular)
    list_params: dict[str, int] = {}
    direct: set[str] = set()
    callable_vars: set[str] = set()
    local_types: dict[str, str] = {}
    for index, arg in enumerate(regular):
        if _is_list_annotation(arg.annotation):
            list_params[arg.arg] = index
            if _is_grown_annotation(arg.annotation):
                direct.add(arg.arg)
        if _is_callable_annotation(arg.annotation):
            callable_vars.add(arg.arg)
        cls_name = _annotation_class_name(arg.annotation)
        if cls_name is not None:
            local_types[arg.arg] = cls_name

    is_main = _is_main_entry(node, regular, has_self=has_self)
    has_list_return = _is_list_annotation(node.returns)
    if is_main:
        return _FunctionListFacts(
            param_names=param_names,
            list_params=list_params,
            direct_promoted=set(),
            call_edges=[],
            return_calls=[],
            stored_fields=set(),
            returns_param=False,
            has_list_return=has_list_return,
            is_main=True,
            local_types=local_types,
        )

    own = list(_own_nodes(node.body))
    if list_params and (
        isinstance(node, ast.AsyncFunctionDef)
        or any(isinstance(item, ast.Yield | ast.YieldFrom) for item in own)
    ):
        direct.update(list_params)

    direct.update(_captured_names(node.body, set(list_params)))

    call_edges: list[tuple[str, ast.expr, int | str]] = []
    return_calls: list[ast.expr] = []
    stored_fields: set[str] = set()
    returns_param = False

    for item in own:
        if _scan_list_item(
            item,
            list_params=list_params,
            callable_vars=callable_vars,
            local_types=local_types,
            direct=direct,
            stored_fields=stored_fields,
            call_edges=call_edges,
            return_calls=return_calls,
            has_list_return=has_list_return,
        ):
            returns_param = True

    return _FunctionListFacts(
        param_names=param_names,
        list_params=list_params,
        direct_promoted=direct,
        call_edges=call_edges,
        return_calls=return_calls,
        stored_fields=stored_fields,
        returns_param=returns_param,
        has_list_return=has_list_return,
        is_main=False,
        local_types=local_types,
    )


def _check_assign_list_param(
    targets: Sequence[ast.expr],
    value: ast.expr,
    list_params: dict[str, int],
    direct: set[str],
    stored_fields: set[str],
) -> None:
    rhs_params = [
        leaf.id
        for leaf in _leaf_exprs(value)
        if isinstance(leaf, ast.Name) and leaf.id in list_params
    ]
    if not rhs_params:
        return
    for target in targets:
        if isinstance(target, ast.Name):
            for param in rhs_params:
                if target.id != param:
                    direct.add(param)
        elif isinstance(target, ast.Attribute):
            direct.update(rhs_params)
            if isinstance(target.value, ast.Name) and target.value.id == "self":
                stored_fields.add(target.attr)
        elif isinstance(target, ast.Subscript):
            direct.update(rhs_params)


def function_list_param_facts(
    node: _Function, *, has_self: bool = False
) -> tuple[frozenset[str], tuple[tuple[str, str, int | str], ...], bool]:
    """Return ``(direct_promoted, call_forwards, returns_param)`` for ``node``."""
    facts = _analyze_function_lists(node, has_self=has_self)
    forwards = tuple(
        sorted(
            (param, _callee_label(func), pos)
            for param, func, pos in facts.call_edges
            if _callee_label(func)
        )
    )
    return frozenset(facts.direct_promoted), forwards, facts.returns_param


def _split_jvm_params(params: str) -> list[str]:
    result: list[str] = []
    i = 0
    while i < len(params):
        start = i
        while i < len(params) and params[i] == "[":
            i += 1
        if i < len(params) and params[i] == "L":
            end = params.find(";", i)
            i = len(params) if end < 0 else end + 1
        else:
            i += 1
        result.append(params[start:i])
    return result


def _java_overrides_method(
    catalog: Any,
    base_internal: str,
    method_name: str,
    param_count: int,
) -> bool:
    if catalog is None or not base_internal:
        return False
    pending: list[str] = [base_internal]
    seen: set[str] = set()
    while pending:
        current = pending.pop()
        if not current or current in seen:
            continue
        seen.add(current)
        methods = catalog.methods_of(current) if hasattr(catalog, "methods_of") else ()
        for m_name, m_params, _m_result, m_is_static in methods:
            if (
                m_name == method_name
                and not m_is_static
                and len(_split_jvm_params(m_params)) == param_count
            ):
                return True
        if hasattr(catalog, "super_of"):
            parent = catalog.super_of(current)
            if parent:
                pending.append(parent)
        if hasattr(catalog, "interfaces_of"):
            pending.extend(iface for iface in catalog.interfaces_of(current) if iface)
    return False


def _resolve_base_internal(
    node: ast.ClassDef, imports: dict[str, str], class_package: str
) -> str | None:
    if len(node.bases) != 1:
        return None
    base = node.bases[0]
    if isinstance(base, ast.Name):
        if base.id in imports:
            return imports[base.id]
        if base.id in _ERRORS or base.id == "object":
            return base.id
        return "/".join(filter(None, (class_package, base.id)))
    if isinstance(base, ast.Attribute):
        return _text(base).replace(".", "/")
    return None


@dataclass
class _CallableEntry:
    key: tuple[str, str]
    node: _Function
    facts: _FunctionListFacts
    module_internal: str
    class_internal: str | None
    class_node: ast.ClassDef | None
    class_base: str | None
    imports: dict[str, str]
    class_package: str
    has_self: bool
    exempt: bool


def _seed_project_promotions(
    project: dict[str, Any] | None,
) -> tuple[
    dict[tuple[str, str], set[int]],
    dict[tuple[str, str], set[str]],
    set[tuple[str, str]],
    dict[str, str | None],
]:
    proj_indices: dict[tuple[str, str], set[int]] = {}
    proj_names: dict[tuple[str, str], set[str]] = {}
    proj_returns: set[tuple[str, str]] = set()
    proj_bases: dict[str, str | None] = {}
    if not project:
        return proj_indices, proj_names, proj_returns, proj_bases
    for owner, local in project.items():
        proj_bases[owner] = getattr(local, "base", None)
        ctor = getattr(local, "constructor", ())
        ctor_names = getattr(local, "constructor_names", ())
        if ctor:
            c_idx = {
                i
                for i, p in enumerate(ctor)
                if str(p) == "Ljava/util/ArrayList;" or str(p).startswith("arraylist:")
            }
            if c_idx:
                proj_indices[(owner, "__init__")] = c_idx
                proj_names[(owner, "__init__")] = {
                    ctor_names[i] for i in c_idx if i < len(ctor_names)
                }
        for mname, sig in getattr(local, "methods", {}).items():
            m_idx = {
                i
                for i, p in enumerate(sig.parameters)
                if str(p) == "Ljava/util/ArrayList;" or str(p).startswith("arraylist:")
            }
            if m_idx:
                proj_indices[(owner, mname)] = m_idx
                proj_names[(owner, mname)] = {
                    sig.parameter_names[i]
                    for i in m_idx
                    if i < len(sig.parameter_names)
                }
            if str(sig.result) == "Ljava/util/ArrayList;" or str(sig.result).startswith(
                "arraylist:"
            ):
                proj_returns.add((owner, mname))
    return proj_indices, proj_names, proj_returns, proj_bases


def _walk_class_method(
    owner: str,
    method_name: str,
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
) -> tuple[str, str] | None:
    current: str | None = owner
    seen: set[str] = set()
    while current and current not in seen:
        seen.add(current)
        if (current, method_name) in callables or current in proj_bases:
            return (current, method_name)
        current = class_bases.get(current, proj_bases.get(current))
    return None


def _resolve_call_targets(
    entry: _CallableEntry,
    callee_expr: ast.expr,
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
) -> list[tuple[str, str]]:
    if isinstance(callee_expr, ast.Name):
        name = callee_expr.id
        targets: list[tuple[str, str]] = []
        if (entry.module_internal, name) in callables:
            targets.append((entry.module_internal, name))
        same_cls = "/".join(filter(None, (entry.class_package, name)))
        if (same_cls, "__init__") in callables or same_cls in proj_bases:
            targets.append((same_cls, "__init__"))
        imported = entry.imports.get(name)
        if imported:
            if (imported, "__init__") in callables or imported in proj_bases:
                targets.append((imported, "__init__"))
            mod, sep, fn = imported.rpartition("/")
            if sep and ((mod, fn) in callables or mod in proj_bases):
                targets.append((mod, fn))
        return targets
    if not isinstance(callee_expr, ast.Attribute):
        return []
    attr = callee_expr.attr
    recv = callee_expr.value
    if isinstance(recv, ast.Name) and recv.id == "self" and entry.class_internal:
        found = _walk_class_method(
            entry.class_internal, attr, callables, class_bases, proj_bases
        )
        return [found] if found is not None else []
    if (
        isinstance(recv, ast.Call)
        and isinstance(recv.func, ast.Name)
        and recv.func.id == "super"
        and entry.class_base
    ):
        found = _walk_class_method(
            entry.class_base, attr, callables, class_bases, proj_bases
        )
        return [found] if found is not None else []
    if isinstance(recv, ast.Name):
        mod = entry.imports.get(f"__mod__:{recv.id}") or entry.imports.get(recv.id)
        if mod and ((mod, attr) in callables or mod in proj_bases):
            return [(mod, attr)]
        cls_name = entry.facts.local_types.get(recv.id) or recv.id
        cls_internal = entry.imports.get(cls_name) or "/".join(
            filter(None, (entry.class_package, cls_name))
        )
        found = _walk_class_method(
            cls_internal, attr, callables, class_bases, proj_bases
        )
        return [found] if found is not None else []
    return []


def compute_promoted_list_params(
    modules: Sequence[tuple[str, ast.Module, dict[str, str], str]] | ast.Module,
    *,
    project: dict[str, Any] | None = None,
    catalog: Any | None = None,
    owner: str = "",
    imports: dict[str, str] | None = None,
) -> PromotedListParams:
    """Compute promoted ``$grown[T]`` parameter and return kinds to a fixed point."""
    if isinstance(modules, ast.Module):
        class_pkg = owner.rpartition("/")[0] if "/" in owner else ""
        module_list: list[tuple[str, ast.Module, dict[str, str], str]] = [
            (owner, modules, dict(imports or {}), class_pkg)
        ]
    else:
        module_list = list(modules)

    proj_indices, proj_names, proj_returns, proj_bases = _seed_project_promotions(
        project
    )
    callables: dict[tuple[str, str], _CallableEntry] = {}
    class_bases: dict[str, str | None] = {}
    class_nodes: dict[str, ast.ClassDef] = {}

    for mod_internal, tree, mod_imports, class_pkg in module_list:
        for stmt in tree.body:
            if isinstance(stmt, _Function):
                facts = _analyze_function_lists(stmt, has_self=False)
                key = (mod_internal, stmt.name)
                callables[key] = _CallableEntry(
                    key=key,
                    node=stmt,
                    facts=facts,
                    module_internal=mod_internal,
                    class_internal=None,
                    class_node=None,
                    class_base=None,
                    imports=mod_imports,
                    class_package=class_pkg,
                    has_self=False,
                    exempt=facts.is_main,
                )
            elif isinstance(stmt, ast.ClassDef):
                cls_internal = "/".join(filter(None, (class_pkg, stmt.name)))
                base_internal = _resolve_base_internal(stmt, mod_imports, class_pkg)
                class_bases[cls_internal] = base_internal
                class_nodes[cls_internal] = stmt
                for item in stmt.body:
                    if not isinstance(item, _Function):
                        continue
                    kind = method_kind(item)
                    has_self = kind != "staticmethod"
                    facts = _analyze_function_lists(item, has_self=has_self)
                    key = (cls_internal, item.name)
                    callables[key] = _CallableEntry(
                        key=key,
                        node=item,
                        facts=facts,
                        module_internal=mod_internal,
                        class_internal=cls_internal,
                        class_node=stmt,
                        class_base=base_internal,
                        imports=mod_imports,
                        class_package=class_pkg,
                        has_self=has_self,
                        exempt=facts.is_main,
                    )

    # Mark Java/Android overrides as exempt (must preserve JVM `[T` signature).
    for entry in callables.values():
        if entry.exempt or not entry.has_self or entry.class_internal is None:
            continue
        if entry.node.name == "__init__":
            continue
        ancestor = entry.class_base
        seen: set[str] = set()
        while ancestor and ancestor not in seen:
            seen.add(ancestor)
            if ancestor in class_bases:
                ancestor = class_bases[ancestor]
                continue
            if ancestor in proj_bases:
                ancestor = proj_bases[ancestor]
                continue
            if _java_overrides_method(
                catalog, ancestor, entry.node.name, len(entry.facts.param_names)
            ):
                entry.exempt = True
            break

    override_edges = _collect_override_edges(callables, class_bases, proj_bases)
    promoted, promoted_returns = _seed_initial_promotions(
        callables, proj_indices, proj_returns
    )

    _propagate_list_promotions(
        callables,
        override_edges,
        class_bases,
        proj_bases,
        proj_indices,
        proj_names,
        proj_returns,
        promoted,
        promoted_returns,
    )

    grown_fields_map: dict[str, set[str]] = {}
    for key, entry in callables.items():
        final_params = frozenset(promoted.get(key, ()))
        final_return = key in promoted_returns
        setattr(entry.node, _PROMOTED_LIST_PARAMS_ATTR, final_params)
        setattr(entry.node, _PROMOTED_LIST_RETURN_ATTR, final_return)
        if entry.class_internal and entry.facts.stored_fields and final_params:
            grown_fields_map.setdefault(entry.class_internal, set()).update(
                entry.facts.stored_fields
            )
    for cls_internal, field_names in grown_fields_map.items():
        cls_node = class_nodes.get(cls_internal)
        if cls_node is not None:
            _mark_grown(cls_node, field_names)

    return PromotedListParams(
        params={k: frozenset(v) for k, v in promoted.items() if v},
        returns=frozenset(promoted_returns),
        grown_fields={k: frozenset(v) for k, v in grown_fields_map.items() if v},
    )


def _collect_override_edges(
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
) -> list[tuple[tuple[str, str], tuple[str, str]]]:
    override_edges: list[tuple[tuple[str, str], tuple[str, str]]] = []
    for key, entry in callables.items():
        if entry.exempt or not entry.has_self or entry.node.name == "__init__":
            continue
        ancestor = entry.class_base
        seen_anc: set[str] = set()
        while ancestor and ancestor not in seen_anc:
            seen_anc.add(ancestor)
            parent_key = (ancestor, entry.node.name)
            if parent_key in callables:
                if not callables[parent_key].exempt:
                    override_edges.append((parent_key, key))
                break
            ancestor = class_bases.get(ancestor, proj_bases.get(ancestor))
    return override_edges


def _seed_initial_promotions(
    callables: dict[tuple[str, str], _CallableEntry],
    proj_indices: dict[tuple[str, str], set[int]],
    proj_returns: set[tuple[str, str]],
) -> tuple[dict[tuple[str, str], set[str]], set[tuple[str, str]]]:
    promoted: dict[tuple[str, str], set[str]] = {}
    promoted_returns: set[tuple[str, str]] = set()
    for key, entry in callables.items():
        if entry.exempt:
            promoted[key] = set()
            continue
        initial = set(entry.facts.direct_promoted)
        if key in proj_indices:
            for idx in proj_indices[key]:
                if idx < len(entry.facts.param_names):
                    pname = entry.facts.param_names[idx]
                    if pname in entry.facts.list_params:
                        initial.add(pname)
        promoted[key] = initial
        if entry.facts.has_list_return and (
            entry.facts.returns_param or key in proj_returns
        ):
            promoted_returns.add(key)
    return promoted, promoted_returns


def _propagate_list_promotions(
    callables: dict[tuple[str, str], _CallableEntry],
    override_edges: list[tuple[tuple[str, str], tuple[str, str]]],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
    proj_indices: dict[tuple[str, str], set[int]],
    proj_names: dict[tuple[str, str], set[str]],
    proj_returns: set[tuple[str, str]],
    promoted: dict[tuple[str, str], set[str]],
    promoted_returns: set[tuple[str, str]],
) -> None:
    changed = True
    while changed:
        changed = False
        for key, entry in callables.items():
            if entry.exempt:
                continue
            if _propagate_entry_edges(
                key,
                entry,
                callables,
                class_bases,
                proj_bases,
                proj_indices,
                proj_names,
                proj_returns,
                promoted,
                promoted_returns,
            ):
                changed = True
        for parent_key, child_key in override_edges:
            if _sync_override_pair(
                callables[parent_key],
                callables[child_key],
                promoted,
                promoted_returns,
            ):
                changed = True


def _propagate_entry_edges(
    key: tuple[str, str],
    entry: _CallableEntry,
    callables: dict[tuple[str, str], _CallableEntry],
    class_bases: dict[str, str | None],
    proj_bases: dict[str, str | None],
    proj_indices: dict[tuple[str, str], set[int]],
    proj_names: dict[tuple[str, str], set[str]],
    proj_returns: set[tuple[str, str]],
    promoted: dict[tuple[str, str], set[str]],
    promoted_returns: set[tuple[str, str]],
) -> bool:
    changed = False
    own_promoted = promoted[key]
    for param_name, callee_expr, pos_or_kw in entry.facts.call_edges:
        if param_name in own_promoted:
            continue
        for target in _resolve_call_targets(
            entry, callee_expr, callables, class_bases, proj_bases
        ):
            if _target_param_promoted(
                target, pos_or_kw, callables, promoted, proj_indices, proj_names
            ):
                own_promoted.add(param_name)
                changed = True
                break
    if entry.facts.has_list_return and key not in promoted_returns:
        for callee_expr in entry.facts.return_calls:
            if any(
                target in promoted_returns or target in proj_returns
                for target in _resolve_call_targets(
                    entry, callee_expr, callables, class_bases, proj_bases
                )
            ):
                promoted_returns.add(key)
                changed = True
                break
    return changed


def _target_param_promoted(
    target: tuple[str, str],
    pos_or_kw: int | str,
    callables: dict[tuple[str, str], _CallableEntry],
    promoted: dict[tuple[str, str], set[str]],
    proj_indices: dict[tuple[str, str], set[int]],
    proj_names: dict[tuple[str, str], set[str]],
) -> bool:
    if target in callables:
        target_entry = callables[target]
        target_promoted = promoted.get(target, set())
        if isinstance(pos_or_kw, str):
            return pos_or_kw in target_promoted
        if 0 <= pos_or_kw < len(target_entry.facts.param_names):
            return target_entry.facts.param_names[pos_or_kw] in target_promoted
        return False
    if isinstance(pos_or_kw, str):
        return pos_or_kw in proj_names.get(target, set())
    return pos_or_kw in proj_indices.get(target, set())


def _sync_override_pair(
    parent: _CallableEntry,
    child: _CallableEntry,
    promoted: dict[tuple[str, str], set[str]],
    promoted_returns: set[tuple[str, str]],
) -> bool:
    changed = False
    p_set = promoted[parent.key]
    c_set = promoted[child.key]
    count = min(len(parent.facts.param_names), len(child.facts.param_names))
    for idx in range(count):
        p_name = parent.facts.param_names[idx]
        c_name = child.facts.param_names[idx]
        if (
            p_name in p_set
            and c_name in child.facts.list_params
            and c_name not in c_set
        ):
            c_set.add(c_name)
            changed = True
        if (
            c_name in c_set
            and p_name in parent.facts.list_params
            and p_name not in p_set
        ):
            p_set.add(p_name)
            changed = True
    if parent.facts.has_list_return and child.facts.has_list_return:
        if parent.key in promoted_returns and child.key not in promoted_returns:
            promoted_returns.add(child.key)
            changed = True
        elif child.key in promoted_returns and parent.key not in promoted_returns:
            promoted_returns.add(parent.key)
            changed = True
    return changed


def build_known(
    tree: ast.Module, enclosing_class: ast.ClassDef | None = None
) -> _Known:
    """Build a module-level ``_Known`` table for pass-2 type queries."""
    known = _start_known(tree)
    known.names = _declared_fields(tree)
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
