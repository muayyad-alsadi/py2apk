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
from dataclasses import dataclass, field, replace
from typing import TypeVar

import Py2APK.compiler_j.ast_util
import Py2APK.compiler_j.list_promotion
from Py2APK.compiler_j.ast_util import _ERRORS, _Function
from Py2APK.compiler_j.generic import (
    GROWN_LIST,
    _is_empty_container,
    _is_tuple,
    is_constant_value,
)
from Py2APK.compiler_j.list_changes import added_items
from Py2APK.compiler_j.methods import BUILTIN_RESULTS, method_result
from Py2APK.compiler_j.scopes import function_names, own_nodes, scope_names
from Py2APK.compiler_j.types import (
    _STRING,
    _STRING_ARRAY,
    ORDER_METHODS,
    _DataclassOptions,
    _fits_int,
    _NodeError,
    _parse_dataclass_options,
)


class InferredField(ast.AnnAssign):
    """A field that only an assignment shows. A base class can own it."""


_Types = dict[str, ast.expr]

_LITERALS: tuple[tuple[type, str], ...] = (
    (bool, "bool"),
    (int, "int"),
    (float, "float"),
    (str, "str"),
    (bytes, "bytes"),
)
_NAMES = {"Z": "bool", "I": "int", "F": "float", _STRING: "str", "[B": "bytes"}
"""The Python name of each result in ``methods.py`` that is not a container."""
_NUMBERS = ("int", "long", "float")
_SET_NAMES = ("set", "frozenset")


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
    class_fields: dict[str, _Types] = field(default_factory=dict)
    modules: set[str] = field(default_factory=set)
    orderings: frozenset[str] = frozenset()
    bound: frozenset[str] = frozenset()
    """All names that the module and the enclosing function bind."""

    def inside(self, node: _Function) -> _Known:
        """Return what the body of ``node`` knows: its own names hide others."""
        return replace(self, bound=self.bound | function_names(node).locals)


def _named(name: str, origin: ast.AST) -> ast.expr:
    return ast.copy_location(ast.Name(name, ast.Load()), origin)


def _none(origin: ast.AST) -> ast.expr:
    return ast.copy_location(ast.Constant(None), origin)


def _subscript_parts(node: ast.expr) -> tuple[str, list[ast.expr]] | None:
    if not isinstance(node, ast.Subscript) or not isinstance(node.value, ast.Name):
        return None
    if isinstance(node.slice, ast.Tuple):
        return node.value.id, list(node.slice.elts)
    return node.value.id, [node.slice]


def _is_ellipsis(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value is Ellipsis


def _optional(node: ast.expr) -> ast.expr:
    if "None" in Py2APK.compiler_j.ast_util._text(node).split(" | "):
        return node
    made = ast.BinOp(node, ast.BitOr(), ast.Constant(None))
    return ast.fix_missing_locations(ast.copy_location(made, node))


def _join(left: ast.expr | None, right: ast.expr | None) -> ast.expr | None:
    """Return one type for two values, or ``None`` when there is no one type."""
    if left is None or right is None:
        return None
    if Py2APK.compiler_j.ast_util._text(left) == Py2APK.compiler_j.ast_util._text(right):
        return left
    if Py2APK.compiler_j.ast_util._is_none(left):
        return _optional(right)
    if Py2APK.compiler_j.ast_util._is_none(right):
        return _optional(left)
    if Py2APK.compiler_j.ast_util._text(_optional(left)) == Py2APK.compiler_j.ast_util._text(_optional(right)):
        return _optional(left)
    kinds = {Py2APK.compiler_j.ast_util._text(left), Py2APK.compiler_j.ast_util._text(right)}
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

    def _is_builtin(self, name: str) -> bool:
        """Return whether the program leaves the builtin ``name`` as it is."""
        return name not in self.local and name not in self.known.bound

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
        dunder = self._bitor_method_return(node, left)
        if dunder is not None:
            return dunder
        if Py2APK.compiler_j.ast_util._text(left) == "str":
            return left if isinstance(node.op, ast.Mod | ast.Mult) else self._same(node)
        right = self.type_of(node.right)
        if right is None or not {Py2APK.compiler_j.ast_util._text(left), Py2APK.compiler_j.ast_util._text(right)} <= set(_NUMBERS):
            return None
        if isinstance(node.op, ast.Div):
            wide = "long" in {Py2APK.compiler_j.ast_util._text(left), Py2APK.compiler_j.ast_util._text(right)}
            return _named("double" if wide else "float", node)
        return None if isinstance(node.op, ast.Pow) else _join(left, right)

    def _bitor_method_return(
        self, node: ast.BinOp, left: ast.expr
    ) -> ast.expr | None:
        if not isinstance(node.op, ast.BitOr) or not isinstance(left, ast.Name):
            return None
        methods = self.known.class_methods.get(left.id)
        return None if methods is None else methods.get("__or__")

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
                return Py2APK.compiler_j.ast_util._subscript("dict", [key, val], node)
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
        if joins and Py2APK.compiler_j.ast_util._text(left) != Py2APK.compiler_j.ast_util._text(right):
            left = _named("object", node)
        kept = _subscript_parts(self.type_of(node.left) or node.left)
        frozen = kept is not None and kept[0] == "frozenset"
        return Py2APK.compiler_j.ast_util._subscript("frozenset" if frozen else "set", [left], node)

    def _keys_item(self, node: ast.expr) -> ast.expr | None:
        """Return the type of a key when ``node`` is ``d.keys()``."""
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            return None
        return self._iter_call_element(node) if node.func.attr == "keys" else None

    def _container_call(self, node: ast.Call, func: ast.Attribute) -> ast.expr | None:
        """Return the type of a method of ``str``, ``list``, ``dict``, or ``set``."""
        count = len(node.args) + len(node.keywords)
        if any(isinstance(item, ast.Starred) for item in node.args):
            return None
        if self._keys_item(func.value) is not None:
            found = method_result("keys", func.attr, count)
            return _named(_NAMES[found], node) if found in _NAMES else None
        receiver = self.type_of(func.value)
        if receiver is None:
            return None
        parts = _subscript_parts(receiver)
        kind, items = parts or (Py2APK.compiler_j.ast_util._text(receiver), [])
        found = method_result(kind, func.attr, count)
        if found in _NAMES:
            return _named(_NAMES[found], node)
        if found == _STRING_ARRAY:
            text = _named("str", node)
            if not _is_tuple(found):
                return Py2APK.compiler_j.ast_util._subscript("list", [text], node)
            rest = ast.copy_location(ast.Constant(...), node)
            return Py2APK.compiler_j.ast_util._subscript("tuple", [text, rest], node)
        if len(items) != (2 if kind == "dict" else 1):
            return None
        return self._result_of_items(found, receiver, items, node)

    def _result_of_items(
        self, found: str, receiver: ast.expr, items: list[ast.expr], node: ast.Call
    ) -> ast.expr | None:
        """Return the type for a result letter of ``methods.py``."""
        if found in {"x", "v"}:
            return items[-1]
        if found == "?":
            return _optional(items[-1])
        if found == "pair":
            return Py2APK.compiler_j.ast_util._subscript("tuple", items, node)
        if found == "d":
            empty = _is_empty_container(node.args[1])
            return items[-1] if empty else _join(items[-1], self.type_of(node.args[1]))
        if found == "c":
            grown = _subscript_parts(receiver) == (GROWN_LIST, items)
            return Py2APK.compiler_j.ast_util._subscript("list", items, node) if grown else receiver
        if found != "u":
            return None
        other = self.iter_element_type(node.args[0])
        if other is None:
            return None
        same = Py2APK.compiler_j.ast_util._text(other) == Py2APK.compiler_j.ast_util._text(items[0])
        return receiver if same else None

    def _same(self, node: ast.BinOp) -> ast.expr | None:
        left, right = self.type_of(node.left), self.type_of(node.right)
        if left is None or right is None or Py2APK.compiler_j.ast_util._text(left) != Py2APK.compiler_j.ast_util._text(right):
            return None
        return left

    def _list(self, node: ast.List) -> ast.expr | None:
        item = _join_all([self.type_of(item) for item in node.elts])
        return None if item is None else Py2APK.compiler_j.ast_util._subscript("list", [item], node)

    def _tuple(self, node: ast.Tuple) -> ast.expr | None:
        items = [self.type_of(item) for item in node.elts]
        found = [item for item in items if item is not None]
        if not items or len(found) != len(items):
            return None
        return Py2APK.compiler_j.ast_util._subscript("tuple", found, node)

    def _set(self, node: ast.Set) -> ast.expr | None:
        item = _join_all([self.type_of(item) for item in node.elts])
        return None if item is None else Py2APK.compiler_j.ast_util._subscript("set", [item], node)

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
        return Py2APK.compiler_j.ast_util._subscript("dict", [key, value], node)

    def _name(self, node: ast.Name) -> ast.expr | None:
        return self.local.get(node.id) or self.known.names.get(node.id)

    def _attribute(self, node: ast.Attribute) -> ast.expr | None:
        if isinstance(node.value, ast.Name) and node.value.id == "self":
            return self.known.fields.get(node.attr)
        owner = self.type_of(node.value)
        if isinstance(owner, ast.Name):
            if owner.id == "slice" and node.attr in {"start", "stop", "step"}:
                return ast.copy_location(
                    ast.BinOp(_named("int", node), ast.BitOr(), _named("None", node)),
                    node,
                )
            fields = self.known.class_fields.get(owner.id)
            if fields is not None:
                return fields.get(node.attr)
        return None

    def _await(self, node: ast.Await) -> ast.expr | None:
        return self.type_of(node.value)

    def _subscript(self, node: ast.Subscript) -> ast.expr | None:
        receiver = self.type_of(node.value)
        if receiver is None:
            return None
        text = Py2APK.compiler_j.ast_util._text(receiver)
        slice_type = (
            None if isinstance(node.slice, ast.Slice) else self.type_of(node.slice)
        )
        is_slice = isinstance(node.slice, ast.Slice) or (
            isinstance(slice_type, ast.Name) and slice_type.id == "slice"
        )
        if is_slice:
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
        return None if item is None else Py2APK.compiler_j.ast_util._subscript("list", [item], node)

    def _setcomp(self, node: ast.SetComp) -> ast.expr | None:
        item = self._comp_reader(node.generators).type_of(node.elt)
        return None if item is None else Py2APK.compiler_j.ast_util._subscript("set", [item], node)

    def _dictcomp(self, node: ast.DictComp) -> ast.expr | None:
        reader = self._comp_reader(node.generators)
        key = reader.type_of(node.key)
        value = reader.type_of(node.value)
        if key is None or value is None:
            return None
        return Py2APK.compiler_j.ast_util._subscript("dict", [key, value], node)

    def _generatorexp(self, node: ast.GeneratorExp) -> ast.expr | None:
        item = self._comp_reader(node.generators).type_of(node.elt)
        return None if item is None else Py2APK.compiler_j.ast_util._subscript("Iterator", [item], node)

    def _iter_call_element(self, node: ast.Call) -> ast.expr | None:
        if isinstance(node.func, ast.Name):
            name = node.func.id
            if not self._is_builtin(name):
                return None
            if name == "range":
                return _named("int", node)
            if name == "enumerate" and node.args:
                elem = self.iter_element_type(node.args[0])
                if elem is None:
                    return None
                return Py2APK.compiler_j.ast_util._subscript("tuple", [_named("int", node), elem], node)
            if name == "reversed" and node.args:
                return self.iter_element_type(node.args[0])
            if name == "filter" and len(node.args) >= 2:
                return self.iter_element_type(node.args[1])
            if name == "zip" and node.args:
                elems = [self.iter_element_type(arg) for arg in node.args]
                found = [e for e in elems if e is not None]
                return (
                    Py2APK.compiler_j.ast_util._subscript("tuple", found, node)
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
            return Py2APK.compiler_j.ast_util._subscript("tuple", [key, value], node)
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
        text = Py2APK.compiler_j.ast_util._text(seq)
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
        if Py2APK.compiler_j.ast_util._text(func) == "asyncio.run" and len(node.args) == 1:
            return self.type_of(node.args[0])
        if self._is_module_class(func):
            return func
        receiver = self.type_of(func.value)
        if receiver is not None:
            if (
                isinstance(receiver, ast.Name)
                and receiver.id == "slice"
                and func.attr == "indices"
                and len(node.args) == 1
            ):
                return Py2APK.compiler_j.ast_util._subscript(
                    "tuple",
                    [_named("int", node), _named("int", node), _named("int", node)],
                    node,
                )
            methods = self.known.class_methods.get(Py2APK.compiler_j.ast_util._text(receiver))
            if methods is not None:
                return methods.get(func.attr)
        return self._container_call(node, func)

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
            result = BUILTIN_RESULTS.get(target.id)
            if result is not None and self._is_builtin(target.id):
                return _named(_NAMES[result], target)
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
        if not self._is_builtin(name) or name in BUILTIN_RESULTS:
            return self._called_name(func)
        if name in {"max", "min"} and node.args:
            return self._extreme_result(node)
        if name in {"sorted", "list", "tuple", *_SET_NAMES} and len(node.args) == 1:
            return self._collection_result(node, name)
        count = len(node.args)
        starred = any(isinstance(arg, ast.Starred) for arg in node.args)
        if name in {"next", "iter"} and (node.keywords or starred):
            return None
        if name in {"next", "sum"} and 1 <= count <= 2:
            elem = self.iter_element_type(node.args[0])
            return elem if count == 1 else _join(elem, self.type_of(node.args[1]))
        if name == "iter" and 1 <= count <= 2:
            return self._iter_result(node)
        if name in {"divmod", "round"} and 1 <= count <= 2:
            return self._rounded_result(node, name)
        if name == "abs" and count == 1:
            return self.type_of(node.args[0])
        if name == "pow" and count == 3:
            return self.type_of(node.args[2])
        if name == "slice" and 1 <= count <= 3:
            return _named("slice", node)
        return None

    def _iter_result(self, node: ast.Call) -> ast.expr | None:
        """Return the type of ``iter(xs)`` or ``iter(call, stop)``."""
        first = node.args[0]
        if len(node.args) == 1:
            elem = self.iter_element_type(first)
        else:
            elem = self._callable_return_type(first) or self.type_of(node.args[1])
        return None if elem is None else Py2APK.compiler_j.ast_util._subscript("Iterator", [elem], node)

    def _extreme_result(self, node: ast.Call) -> ast.expr | None:
        """Return the type of ``min(...)`` or ``max(...)``."""
        if len(node.args) > 1:
            return _join_all([self.type_of(arg) for arg in node.args])
        elem = self.iter_element_type(node.args[0])
        default = next((kw.value for kw in node.keywords if kw.arg == "default"), None)
        return elem if default is None else _join(elem, self.type_of(default))

    def _collection_result(self, node: ast.Call, name: str) -> ast.expr | None:
        """Return the type of ``list(xs)``, ``sorted(xs)``, ``tuple(xs)``, or a set."""
        elem = self.iter_element_type(node.args[0])
        if elem is None:
            return None
        if name == "tuple":
            rest = ast.copy_location(ast.Constant(...), node)
            return Py2APK.compiler_j.ast_util._subscript(name, [elem, rest], node)
        kind = "list" if name == "sorted" else name
        return Py2APK.compiler_j.ast_util._subscript(kind, [elem], node)

    def _rounded_result(self, node: ast.Call, name: str) -> ast.expr | None:
        """Return the type of ``round(x)``, ``round(x, digits)``, or ``divmod(a, b)``."""
        first = self.type_of(node.args[0])
        kind = "" if first is None else Py2APK.compiler_j.ast_util._text(first)
        if kind not in {*_NUMBERS, "double", "bool"} or node.keywords:
            return None
        if name == "round" and len(node.args) == 1:
            return _named("long" if kind == "long" else "int", node)
        if name == "round":
            return _named("double" if kind == "double" else "float", node)
        both = _join_all([self.type_of(arg) for arg in node.args])
        if both is None or len(node.args) != 2 or kind == "bool":
            return None
        return Py2APK.compiler_j.ast_util._subscript("tuple", [both, both], node)

    def _called_name(self, func: ast.Name) -> ast.expr | None:
        if func.id in self.known.classes:
            return _named(func.id, func)
        if func.id in self.known.returns:
            return self.known.returns[func.id]
        if not self._is_builtin(func.id):
            return None
        result = BUILTIN_RESULTS.get(func.id)
        return None if result is None else _named(_NAMES[result], func)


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
        if argument.annotation is None and not Py2APK.compiler_j.ast_util._is_none(default):
            argument.annotation = reader.type_of(default)
    for argument, default in zip(
        node.args.kwonlyargs, node.args.kw_defaults, strict=True
    ):
        if (
            default is not None
            and argument.annotation is None
            and not Py2APK.compiler_j.ast_util._is_none(default)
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
        types[node.args.vararg.arg] = Py2APK.compiler_j.ast_util._subscript(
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
        types[node.args.kwarg.arg] = Py2APK.compiler_j.ast_util._subscript(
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
    if Py2APK.compiler_j.ast_util._text(kind) == "str":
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
    methods = known.class_methods.get(Py2APK.compiler_j.ast_util._text(manager))
    if methods is None:
        return None
    return methods.get("__aenter__" if is_async else "__enter__")


def _function_reader(
    node: _Function, known: _Known, outer: _Types | None = None
) -> _Reader:
    """Return a reader for the body of ``node``. It knows the clear local types."""
    types: _Types = dict(outer) if outer else {}
    types.update(_parameters(node, known))
    known = known.inside(node)
    args = node.args.posonlyargs + node.args.args
    if "self" in known.names and "self" not in types and args and args[0].arg == "self":
        types["self"] = known.names["self"]
    unclear: set[str] = set()
    for item in own_nodes(node.body):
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
    return _Reader(known, types)


def _write_return(node: _Function, known: _Known) -> None:
    """Annotate the result of ``node`` when its returns have one type."""
    reader = _function_reader(node, known)
    if node.returns is not None:
        return
    values: list[ast.expr | None] = []
    for item in own_nodes(node.body):
        if isinstance(item, ast.Yield | ast.YieldFrom):
            return
        if isinstance(item, ast.Return):
            values.append(item.value)
    if all(value is None for value in values) or node.name == "__init__":
        node.returns = _none(node)
        return
    kinds = [
        _none(node) if value is None else reader.type_of(value) for value in values
    ]
    result = _join_all(kinds)
    if result is not None and not Py2APK.compiler_j.ast_util._is_none(result):
        node.returns = result


def _field_values(node: _Function) -> Iterator[tuple[str, ast.stmt, ast.expr | None]]:
    """Yield the name, the statement, and the value of each ``self.name =``."""
    for item in own_nodes(node.body):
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
    properties = {item.name for item in methods if Py2APK.compiler_j.ast_util.method_kind(item) == "property"}
    found: _Types = {}
    unclear: dict[str, ast.AST] = {}
    for method in methods:
        reader = _function_reader(method, known)
        for name, statement, value in _field_values(method):
            if name in declared or name in properties:
                continue
            if isinstance(statement, ast.AnnAssign):
                found[name] = statement.annotation
                declared[name] = statement.annotation
                known.fields[name] = statement.annotation
                unclear.pop(name, None)
                continue
            kind = None if value is None else reader.type_of(value)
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
        if name in unclear or Py2APK.compiler_j.ast_util._is_none(kind):
            continue
        made = InferredField(ast.Name(name, ast.Store()), kind, None, 1)
        ast.fix_missing_locations(ast.copy_location(made, kind))
        node.body.append(made)


def _linked_self_fields(methods: list[_Function]) -> dict[str, set[str]]:
    """Return undirected alias groups among ``self.<attr>`` fields in ``methods``."""
    adj: dict[str, set[str]] = {}
    for method in methods:
        graph = Py2APK.compiler_j.list_promotion._scope_alias_graph(list(own_nodes(method.body)))
        for left, right in Py2APK.compiler_j.list_promotion._attr_links_from_graph(graph):
            adj.setdefault(left, set()).add(right)
            adj.setdefault(right, set()).add(left)
    groups: dict[str, set[str]] = {}
    for attr in adj:
        if attr in groups:
            continue
        comp = Py2APK.compiler_j.list_promotion._connected_nodes(adj, attr)
        for member in comp:
            groups[member] = comp
    return groups


def _ior_dict_parts(
    reader: _Reader, value: ast.expr
) -> tuple[ast.expr, ast.expr] | None:
    """Return ``(key_type, val_type)`` merged by ``d |= value``, or ``None``."""
    direct = _dict_parts(reader.type_of(value))
    if direct is not None:
        return direct
    elem = reader.iter_element_type(value)
    if elem is None:
        return None
    parts = _subscript_parts(elem)
    if parts is None:
        if Py2APK.compiler_j.ast_util._text(elem) == "str":
            return _named("str", value), _named("str", value)
        return None
    head, args = parts
    if head == "tuple" and len(args) == 2:
        return (args[0], args[0]) if _is_ellipsis(args[1]) else (args[0], args[1])
    if head in {"list", GROWN_LIST} and len(args) == 1:
        return args[0], args[0]
    return None


def _target_hits(target: ast.expr, names: set[str]) -> bool:
    return any(
        isinstance(node, ast.Name) and node.id in names for node in ast.walk(target)
    )


def _mutates_dict_name(node: ast.AST, names: set[str]) -> bool:
    if isinstance(node, ast.Nonlocal) and names.intersection(node.names):
        return True
    if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
        return node.target.id in names
    if isinstance(node, ast.Assign):
        return any(
            isinstance(t, ast.Subscript)
            and isinstance(t.value, ast.Name)
            and t.value.id in names
            for t in node.targets
        )
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"update", "setdefault"}
        and isinstance(node.func.value, ast.Name)
    ):
        return node.func.value.id in names
    return False


def _nested_mutates_dict(nodes: list[ast.AST], names: set[str]) -> bool:
    for item in nodes:
        if not isinstance(item, _Function):
            continue
        if any(_mutates_dict_name(sub, names) for sub in ast.walk(item)):
            return True
    return False


def _assign_target_evidence(
    target: ast.expr,
    value: ast.expr,
    alias_names: set[str],
    reader: _Reader,
    keys: list[ast.expr],
    vals: list[ast.expr],
) -> bool:
    if isinstance(target, ast.Name) and target.id in alias_names:
        if _is_empty_dict(value) or (
            isinstance(value, ast.Name) and value.id in alias_names
        ):
            return True
        parts = _dict_parts(reader.type_of(value))
        if parts is None:
            return False
        keys.append(parts[0])
        vals.append(parts[1])
        return True
    if (
        isinstance(target, ast.Subscript)
        and isinstance(target.value, ast.Name)
        and target.value.id in alias_names
    ):
        key, val = reader.type_of(target.slice), reader.type_of(value)
        if key is None or val is None:
            return False
        keys.append(key)
        vals.append(val)
        return True
    if isinstance(target, ast.Tuple | ast.List):
        return not _target_hits(target, alias_names)
    return True


def _update_dict_evidence(
    call: ast.Call,
    reader: _Reader,
    keys: list[ast.expr],
    vals: list[ast.expr],
) -> bool:
    if len(call.args) != 1 or call.keywords:
        return False
    if _is_empty_dict(call.args[0]):
        return True
    parts = _ior_dict_parts(reader, call.args[0])
    if parts is None:
        return False
    keys.append(parts[0])
    vals.append(parts[1])
    return True


def _setdefault_dict_evidence(
    call: ast.Call,
    reader: _Reader,
    keys: list[ast.expr],
    vals: list[ast.expr],
) -> bool:
    if len(call.args) != 2 or call.keywords:
        return False
    key, val = reader.type_of(call.args[0]), reader.type_of(call.args[1])
    if key is None or val is None:
        return False
    keys.append(key)
    vals.append(val)
    return True


def _call_dict_evidence(
    call: ast.Call,
    alias_names: set[str],
    reader: _Reader,
    keys: list[ast.expr],
    vals: list[ast.expr],
) -> bool:
    if not isinstance(call.func, ast.Attribute) or not isinstance(
        call.func.value, ast.Name
    ):
        return True
    if call.func.value.id not in alias_names:
        return True
    if call.func.attr == "update":
        return _update_dict_evidence(call, reader, keys, vals)
    if call.func.attr == "setdefault":
        return _setdefault_dict_evidence(call, reader, keys, vals)
    return True


def _binds_other_stmt(item: ast.AST, alias_names: set[str]) -> bool:
    if isinstance(item, ast.For | ast.AsyncFor):
        return _target_hits(item.target, alias_names)
    if isinstance(item, ast.With | ast.AsyncWith):
        return any(
            w.optional_vars is not None and _target_hits(w.optional_vars, alias_names)
            for w in item.items
        )
    if isinstance(item, ast.ExceptHandler):
        return item.name in alias_names
    if isinstance(item, ast.NamedExpr):
        return item.target.id in alias_names
    return False


def _ann_assign_dict_evidence(
    item: ast.AnnAssign,
    alias_names: set[str],
    keys: list[ast.expr],
    vals: list[ast.expr],
) -> bool:
    if not isinstance(item.target, ast.Name) or item.target.id not in alias_names:
        return True
    parts = _dict_parts(item.annotation)
    if parts is None:
        return False
    keys.append(parts[0])
    vals.append(parts[1])
    return True


def _aug_assign_dict_evidence(
    item: ast.AugAssign,
    alias_names: set[str],
    reader: _Reader,
    keys: list[ast.expr],
    vals: list[ast.expr],
) -> tuple[bool, bool]:
    if not isinstance(item.target, ast.Name) or item.target.id not in alias_names:
        return True, False
    if not isinstance(item.op, ast.BitOr):
        return False, False
    if _is_empty_dict(item.value):
        return True, False
    parts = _ior_dict_parts(reader, item.value)
    if parts is None:
        return False, False
    keys.append(parts[0])
    vals.append(parts[1])
    return True, True


def _stmt_dict_evidence(
    item: ast.AST,
    alias_names: set[str],
    reader: _Reader,
    keys: list[ast.expr],
    vals: list[ast.expr],
) -> tuple[bool, bool]:
    if isinstance(item, ast.AnnAssign):
        return _ann_assign_dict_evidence(item, alias_names, keys, vals), False
    if isinstance(item, ast.Assign):
        ok = all(
            _assign_target_evidence(t, item.value, alias_names, reader, keys, vals)
            for t in item.targets
        )
        return ok, False
    if isinstance(item, ast.AugAssign):
        return _aug_assign_dict_evidence(item, alias_names, reader, keys, vals)
    if isinstance(item, ast.Call):
        return _call_dict_evidence(item, alias_names, reader, keys, vals), False
    return not _binds_other_stmt(item, alias_names), False


def _infer_component_dict_type(
    nodes: list[ast.AST],
    comp: set[tuple[str, str]],
    blocked: set[str],
    reader: _Reader,
) -> ast.expr | None:
    if any(tag != "name" for tag, _ in comp):
        return None
    alias_names = {ident for _, ident in comp}
    if alias_names & blocked or _nested_mutates_dict(nodes, alias_names):
        return None
    keys: list[ast.expr] = []
    vals: list[ast.expr] = []
    saw_ior = False
    for item in nodes:
        ok, is_ior = _stmt_dict_evidence(item, alias_names, reader, keys, vals)
        if not ok:
            return None
        saw_ior = saw_ior or is_ior
    if not saw_ior:
        return None
    key = _join_all(list(keys))
    val = _join_all(list(vals))
    if key is None or val is None:
        return None
    if Py2APK.compiler_j.ast_util._is_none(key) or Py2APK.compiler_j.ast_util._is_none(
        val
    ):
        return None
    return Py2APK.compiler_j.ast_util._subscript("dict", [key, val], keys[0])


def _child_stmt_lists(stmt: ast.stmt) -> list[list[ast.stmt]]:
    if isinstance(stmt, _Function | ast.ClassDef):
        return []
    lists: list[list[ast.stmt]] = []
    for attr in ("body", "orelse", "finalbody"):
        inner = getattr(stmt, attr, None)
        if isinstance(inner, list):
            lists.append(inner)
    lists.extend(handler.body for handler in getattr(stmt, "handlers", ()))
    lists.extend(case.body for case in getattr(stmt, "cases", ()))
    return lists


def _rewrite_empty_dict_stmts(statements: list[ast.stmt], resolved: _Types) -> bool:
    changed = False
    for index, stmt in enumerate(statements):
        if (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
            and _is_empty_dict(stmt.value)
        ):
            kind = resolved.get(stmt.targets[0].id)
            if kind is not None:
                ann = ast.AnnAssign(
                    stmt.targets[0], copy.deepcopy(kind), stmt.value, 1
                )
                statements[index] = ast.fix_missing_locations(
                    ast.copy_location(ann, stmt)
                )
                changed = True
                continue
        for inner in _child_stmt_lists(stmt):
            changed = _rewrite_empty_dict_stmts(inner, resolved) or changed
    return changed


def _infer_empty_dicts_in_body(
    body: list[ast.stmt], reader: _Reader, blocked: set[str]
) -> bool:
    """Annotate alias-safe ``a = {}`` targets that are later merged with ``|=``."""
    nodes = list(own_nodes(body))
    candidates = {
        item.targets[0].id
        for item in nodes
        if isinstance(item, ast.Assign)
        and len(item.targets) == 1
        and isinstance(item.targets[0], ast.Name)
        and _is_empty_dict(item.value)
    }
    if not candidates:
        return False
    graph = Py2APK.compiler_j.list_promotion._scope_alias_graph(nodes)
    scope = scope_names(body)
    all_blocked = blocked | scope.globals | scope.nonlocals
    seen: set[str] = set()
    resolved: _Types = {}
    for name in sorted(candidates):
        if name in seen:
            continue
        comp = Py2APK.compiler_j.list_promotion._connected_nodes(graph, ("name", name))
        seen.update(ident for tag, ident in comp if tag == "name")
        kind = _infer_component_dict_type(nodes, comp, all_blocked, reader)
        if kind is None:
            continue
        for tag, ident in comp:
            if tag == "name" and ident in candidates:
                resolved[ident] = kind
    return bool(resolved) and _rewrite_empty_dict_stmts(body, resolved)


def _infer_empty_dicts_in_function(
    node: _Function, known: _Known, outer: _Types | None = None
) -> None:
    """Infer alias-safe ``a = {}; a |= ...`` annotations in ``node`` and nested defs."""
    reader = _function_reader(node, known, outer)
    params = function_names(node).params
    if _infer_empty_dicts_in_body(node.body, reader, params):
        reader = _function_reader(node, known, outer)
    for item in own_nodes(node.body):
        if isinstance(item, _Function):
            _infer_empty_dicts_in_function(item, known, reader.local)


def _collect_field_ior(
    item: ast.AST,
    kind: str,
    method_places: set[str],
    reader: _Reader,
    keys: list[ast.expr | None],
    items: list[ast.expr | None],
) -> bool:
    if kind != "dict" or not isinstance(item, ast.AugAssign):
        return True
    if not isinstance(item.op, ast.BitOr):
        return True
    if Py2APK.compiler_j.ast_util._text(item.target) not in method_places:
        return True
    if _is_empty_dict(item.value):
        return True
    parts = _ior_dict_parts(reader, item.value)
    if parts is None:
        return False
    keys.append(parts[0])
    items.append(parts[1])
    return True


def _collect_field_item(
    item: ast.AST,
    kind: str,
    method_places: set[str],
    reader: _Reader,
    keys: list[ast.expr | None],
    items: list[ast.expr | None],
) -> tuple[str, bool]:
    added = added_items(item)
    if (
        added is not None
        and Py2APK.compiler_j.ast_util._text(added.place) in method_places
    ):
        read = reader.iter_element_type if added.spreads else reader.type_of
        items.append(read(added.value))
        kind = "set" if added.container == "set" else kind
    if not _collect_field_ior(item, kind, method_places, reader, keys, items):
        return kind, False
    if isinstance(item, ast.Assign):
        for target in item.targets:
            if (
                isinstance(target, ast.Subscript)
                and Py2APK.compiler_j.ast_util._text(target.value) in method_places
            ):
                keys.append(reader.type_of(target.slice))
                items.append(reader.type_of(item.value))
    return kind, True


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
        nodes = list(own_nodes(method.body))
        graph = Py2APK.compiler_j.list_promotion._scope_alias_graph(nodes)
        method_places = set(places)
        for attr in linked:
            for tag, ident in Py2APK.compiler_j.list_promotion._connected_nodes(graph, ("attr", attr)):
                if tag == "name":
                    method_places.add(ident)
        reader = _function_reader(method, known)
        for item in nodes:
            kind, ok = _collect_field_item(
                item, kind, method_places, reader, keys, items
            )
            if not ok:
                return None
    joined = _join_all(items)
    if joined is None or Py2APK.compiler_j.ast_util._is_none(joined):
        return None
    if kind != "dict":
        return Py2APK.compiler_j.ast_util._subscript(kind, [joined], value)
    key = _join_all(keys)
    return None if key is None else Py2APK.compiler_j.ast_util._subscript(kind, [key, joined], value)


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
    if kind is None or Py2APK.compiler_j.ast_util._is_none(kind) or not isinstance(target, ast.Name):
        return None
    return ast.copy_location(ast.AnnAssign(target, kind, item.value, 1), item)


def _is_super_init(node: ast.stmt) -> bool:
    return isinstance(node, ast.Expr) and Py2APK.compiler_j.ast_util._text(node.value).startswith(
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


def _dataclass_decorator(node: ast.ClassDef, known: _Known) -> ast.expr | None:
    for item in node.decorator_list:
        target = item.func if isinstance(item, ast.Call) else item
        if Py2APK.compiler_j.ast_util._text(target) in known.records:
            return item
    return None


def _factory_value(node: ast.expr) -> ast.expr:
    """Return the value that ``field(default=...)`` gives, or ``node``."""
    if not isinstance(node, ast.Call) or Py2APK.compiler_j.ast_util._text(node.func) not in {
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
    kept = [item for item in node.decorator_list if Py2APK.compiler_j.ast_util._text(item) not in known.orderings]
    if len(kept) == len(node.decorator_list):
        return
    node.decorator_list = kept
    own = {item.name: item for item in node.body if isinstance(item, ast.FunctionDef)}
    roots = [name for name in _DERIVED_ORDER if name in own]
    if not roots or len(own[roots[0]].args.args) != 2:
        raise _NodeError(node, "total_ordering needs one of <, <=, >, and >=")
    root = own[roots[0]]
    accepted = root.args.args[1].annotation or _named("object", root)
    tests = root.returns is not None and Py2APK.compiler_j.ast_util._text(root.returns) != "bool"
    result = "bool | None" if tests else "bool"
    none = "    if found is None:\n        return None\n" if tests else ""
    for name, value in _DERIVED_ORDER[root.name].items():
        _add_methods(
            node,
            f"def {name}(self, other: {Py2APK.compiler_j.ast_util._text(accepted)}) -> {result}:\n"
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


def _complete_dataclass(
    node: ast.ClassDef, options: _DataclassOptions
) -> None:
    """Add the methods that ``@dataclass`` makes."""
    names: list[str] = []
    for item in node.body:
        if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
            names.append(item.target.id)
            if item.value is not None:
                item.value = _factory_value(item.value)
    if options.repr:
        shown = ", ".join(f"{name}={{self.{name}!r}}" for name in names)
        _add_methods(
            node,
            f"def __repr__(self) -> str:\n    return f'{node.name}({shown})'\n",
        )
    if options.eq:
        tests = "".join(
            f"    if self.{name} != that.{name}:\n        return False\n"
            for name in names
        )
        _add_methods(
            node,
            f"def __eq__(self, other: object) -> bool:\n"
            f"    if not isinstance(other, {node.name}):\n        return False\n"
            f"    that = cast({node.name}, other)\n{tests}    return True\n",
        )
    if options.order:
        _add_field_order(node, names)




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


_T = TypeVar("_T")


def _method_returns(node: ast.ClassDef) -> dict[str, ast.expr]:
    return {
        item.name: item.returns
        for item in node.body
        if isinstance(item, _Function) and item.returns is not None
    }


def _infer_class(node: ast.ClassDef, known: _Known) -> None:
    names = {**known.names, "self": _named(node.name, node)}
    own = replace(known, names=names)
    _lower_not_implemented(node)
    _complete_ordering(node, known)
    dc_decorator = _dataclass_decorator(node, known)
    record = dc_decorator is not None
    if dc_decorator is not None:
        _complete_dataclass(node, _parse_dataclass_options(dc_decorator))
    else:
        _add_to_init(node, _class_values(node, known))
    own.fields = _declared_fields(node)
    own.methods = _method_returns(node)
    for _pass in range(2):
        for item in node.body:
            if isinstance(item, _Function):
                _infer_empty_dicts_in_function(item, own)
                _write_return(item, own)
        own.methods = _method_returns(node)
        known.class_methods[node.name] = dict(own.methods)
        for item in node.body:
            if not isinstance(item, _Function) or Py2APK.compiler_j.ast_util.method_kind(item) != "property":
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
    known.bound = frozenset(scope_names(tree.body).bound)
    known.modules = {name for name in _imported(tree, ast.Import) if "." not in name}
    known.orderings = _ordering_names(tree)
    known.classes |= {item.name for item in tree.body if isinstance(item, ast.ClassDef)}
    known.class_methods = {
        item.name: _method_returns(item)
        for item in tree.body
        if isinstance(item, ast.ClassDef)
    }
    known.class_fields = {
        item.name: _declared_fields(item)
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
    global_names = _collect_global_names(tree)
    setattr(tree, _GLOBAL_NAMES_ATTR, global_names)
    known = _start_known(tree)
    _annotate_module(tree, known, literal=True)
    functions = [item for item in tree.body if isinstance(item, _Function)]
    for _pass in range(2):
        if _infer_empty_dicts_in_body(
            tree.body, _Reader(known, dict(known.names)), set(global_names)
        ):
            known.names = _declared_fields(tree)
        for item in functions:
            _infer_empty_dicts_in_function(item, known)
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
    grown = Py2APK.compiler_j.list_promotion._grown_fields(tree)
    for item in classes.values():
        _infer_class(item, known)
        _add_constructor(item, classes, imported)
        Py2APK.compiler_j.list_promotion._mark_grown(item, grown)
    Py2APK.compiler_j.list_promotion.compute_promoted_list_params(tree)
    return tree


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
    return _function_reader(node, known, outer).local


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
    reader = _function_reader(node, known, outer)
    values: list[ast.expr | None] = []
    for item in own_nodes(node.body):
        if isinstance(item, ast.Yield | ast.YieldFrom):
            return None
        if isinstance(item, ast.Return):
            values.append(item.value)
    if all(value is None for value in values) or node.name == "__init__":
        return _none(node)
    kinds = [
        _none(node) if value is None else reader.type_of(value) for value in values
    ]
    result = _join_all(kinds)
    return None if result is None or Py2APK.compiler_j.ast_util._is_none(result) else result
