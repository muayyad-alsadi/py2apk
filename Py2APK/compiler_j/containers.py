"""Methods and operators of list, dict, set, tuple, str, and bytes."""

from __future__ import annotations

import ast
from dataclasses import dataclass

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.comprehensions import _InnerFor, _listed
from Py2APK.compiler_j.generic import (
    _OBJECT,
    _OBJECT_ARRAY,
    GROWN_LIST,
    _array_of,
    _conflict,
    _entry_type,
    _fixed_tuple,
    _grown_list,
    _has_entries,
    _is_empty_container,
    _is_tuple,
    _items_of,
    _keys_view,
    _map_items,
    _map_type,
    _mark_of,
    _set_type,
    _tuple_items,
    _tuple_of,
    _tuple_type,
    _Typed,
)
from Py2APK.compiler_j.list_changes import GROW_METHODS
from Py2APK.compiler_j.types import (
    _ARRAY_LIST,
    _BOX_METHODS,
    _HASH_SET,
    _LINKED_HASH_MAP,
    _STRING,
    _STRING_ARRAY,
    JasminCompilerError,
    _internal_name,
    _list_element,
    _literal_int,
    _numeric,
    _optional_descriptor,
    _unboxed,
    _wide_literal,
)

_MAP = "java/util/Map"
_LIST = "Ljava/util/ArrayList;"


def _is_empty_kind(node: ast.expr, literal: type[ast.expr], name: str) -> bool:
    """Return whether ``node`` is an empty ``literal`` or ``name()``."""
    if not _is_empty_container(node):
        return False
    return isinstance(node, literal) or (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == name
    )


@dataclass(frozen=True)
class _Method:
    """One container method: the Java call, its arguments, and its result.

    An argument letter is ``x`` for a new item, ``k`` and ``v`` for a new key
    and its value, ``f`` for an item or a key to find, ``i`` for int, ``s`` for
    str, ``b`` for bytes, ``c`` for the same container type, ``l`` for a loop
    over items of that type, and ``a`` for a loop over items of any type.
    ``default`` is the text to push for a missing one.
    """

    call: str
    arguments: str = ""
    result: str = "V"
    default: str = ""


def _helper(name: str, parameters: str, result: str) -> str:
    return f"invokestatic py2apk/{name}({parameters}){result}"


_LIST_METHODS = {
    ("append", 1): _Method("invokevirtual java/util/ArrayList/add(Ljava/lang/Object;)Z", "x", "pop"),
    ("pop", 0): _Method(_helper("list_pop", _LIST + "I", _OBJECT), "", "x", "iconst_m1"),
    ("pop", 1): _Method(_helper("list_pop", _LIST + "I", _OBJECT), "i", "x"),
    ("insert", 2): _Method(_helper("list_insert", _LIST + "I" + _OBJECT, "V"), "ix"),
    ("remove", 1): _Method(_helper("list_remove", _LIST + _OBJECT, "V"), "f"),
    ("index", 1): _Method(_helper("list_index", _LIST + _OBJECT, "I"), "f", "I"),
    ("count", 1): _Method(_helper("list_count", _LIST + _OBJECT, "I"), "f", "I"),
    ("clear", 0): _Method("invokevirtual java/util/ArrayList/clear()V"),
    ("reverse", 0): _Method("invokestatic java/util/Collections/reverse(Ljava/util/List;)V"),
    ("copy", 0): _Method(_helper("list_copy", _LIST, _LIST), "", "c"),
    ("extend", 1): _Method("invokevirtual java/util/ArrayList/addAll(Ljava/util/Collection;)Z", "l", "pop"),
    ("sort", 0): _Method(_helper("list_assign", _LIST + _LIST, "V"), "l"),
}
_SET = _HASH_SET
_COLLECTION = "Ljava/util/Collection;"
_SET_AND_ITEMS = "Ljava/util/Set;" + _COLLECTION
_SET_METHODS = {
    ("add", 1): _Method("invokevirtual java/util/HashSet/add(Ljava/lang/Object;)Z", "x", "pop"),
    ("discard", 1): _Method("invokevirtual java/util/HashSet/remove(Ljava/lang/Object;)Z", "f", "pop"),
    ("remove", 1): _Method(_helper("set_remove", _SET + _OBJECT, "V"), "f"),
    ("clear", 0): _Method("invokevirtual java/util/HashSet/clear()V"),
    ("copy", 0): _Method(_helper("set_copy", _SET, _SET), "", "c"),
    ("pop", 0): _Method(_helper("set_pop", _SET, _OBJECT), "", "x"),
    ("union", 1): _Method(_helper("set_union", _SET_AND_ITEMS, _SET), "a", "u"),
    ("intersection", 1): _Method(_helper("set_both", _SET_AND_ITEMS, _SET), "a", "c"),
    ("difference", 1): _Method(_helper("set_minus", _SET_AND_ITEMS, _SET), "a", "c"),
    ("symmetric_difference", 1): _Method(_helper("set_either", _SET_AND_ITEMS, _SET), "a", "u"),
    ("issubset", 1): _Method(_helper("set_issubset", _SET + _COLLECTION, "Z"), "a", "Z"),
    ("issuperset", 1): _Method("invokevirtual java/util/HashSet/containsAll(Ljava/util/Collection;)Z", "a", "Z"),
    ("isdisjoint", 1): _Method(_helper("set_isdisjoint", _SET_AND_ITEMS, "Z"), "a", "Z"),
    ("update", 1): _Method("invokevirtual java/util/HashSet/addAll(Ljava/util/Collection;)Z", "l", "pop"),
    ("intersection_update", 1): _Method("invokevirtual java/util/HashSet/retainAll(Ljava/util/Collection;)Z", "a", "pop"),
    ("difference_update", 1): _Method("invokevirtual java/util/HashSet/removeAll(Ljava/util/Collection;)Z", "a", "pop"),
    ("symmetric_difference_update", 1): _Method(_helper("set_xor_update", _SET + _COLLECTION, "V"), "l"),
}
_SET_OPERATORS: dict[type[ast.operator], str] = {
    ast.BitOr: "union",
    ast.BitAnd: "both",
    ast.Sub: "minus",
    ast.BitXor: "either",
}
_VIEW_METHODS = {("isdisjoint", 1): _SET_METHODS["isdisjoint", 1]}
"""The methods of ``d.keys()`` that are not Java methods."""
_ENTRIES_METHODS = {
    ("isdisjoint", 1): _Method(_helper("isdisjoint", _OBJECT * 2, "Z"), "a", "Z"),
}
"""The methods of ``d.items()``. It needs a set of tuples first."""
_NOT_OF_VIEW = frozenset(name for name, _ in _SET_METHODS)
_CHANGES_SET = frozenset(
    {"add", "clear", "discard", "pop", "remove", "update"}
    | {name for name in _NOT_OF_VIEW if name.endswith("_update")}
)
"""The methods that a ``frozenset`` does not have."""
_OBJECT_METHODS = {
    ("pop", 0): _Method(_helper("pop", _OBJECT, _OBJECT), "", "x"),
    ("pop", 1): _Method(_helper("pop_key", _OBJECT * 2, _OBJECT), "x", "x"),
    ("pop", 2): _Method(_helper("pop_or", _OBJECT * 3, _OBJECT), "xx", "x"),
    ("isdisjoint", 1): _Method(_helper("isdisjoint", _OBJECT * 2, "Z"), "x", "Z"),
}
"""The methods of more than one Python type, for a value with no type."""
_DICT = "Ljava/util/Map;"
_DICT_METHODS = {
    ("get", 1): _Method(f"invokeinterface {_MAP}/get({_OBJECT}){_OBJECT} 2", "f", "?"),
    ("get", 2): _Method(_helper("dict_get", _DICT + _OBJECT + _OBJECT, _OBJECT), "fd", "d"),
    ("pop", 1): _Method(_helper("dict_pop", _DICT + _OBJECT, _OBJECT), "f", "v"),
    ("pop", 2): _Method(_helper("dict_take", _DICT + _OBJECT + _OBJECT, _OBJECT), "fd", "d"),
    ("popitem", 0): _Method(_helper("dict_popitem", _DICT, _OBJECT_ARRAY), "", "pair"),
    ("setdefault", 1): _Method(_helper("dict_setdefault", _DICT + _OBJECT + _OBJECT, _OBJECT), "k", "?", "aconst_null"),
    ("setdefault", 2): _Method(_helper("dict_setdefault", _DICT + _OBJECT + _OBJECT, _OBJECT), "kv", "v"),
    ("update", 1): _Method(f"invokeinterface {_MAP}/putAll({_DICT})V 2", "c"),
    ("clear", 0): _Method(f"invokeinterface {_MAP}/clear()V 1"),
    ("copy", 0): _Method(_helper("dict_copy", _DICT, _LINKED_HASH_MAP), "", "c"),
    ("keys", 0): _Method(f"invokeinterface {_MAP}/keySet()Ljava/util/Set; 1", "", "keys"),
    ("values", 0): _Method(f"invokeinterface {_MAP}/values()Ljava/util/Collection; 1", "", "values"),
    ("items", 0): _Method(f"invokeinterface {_MAP}/entrySet()Ljava/util/Set; 1", "", "entries"),
}


def _text_method(
    name: str, arguments: str = "", result: str = _STRING, default: str = ""
) -> _Method:
    parameters = "".join({"s": _STRING, "i": "I"}[item] for item in arguments)
    if default:
        parameters += _STRING if default.startswith("ldc") else "I"
    return _Method(
        _helper(f"str_{name}", _STRING + parameters, result), arguments, result, default
    )


_BLANK = 'ldc " "'
_STR_METHODS = {
    ("split", 0): _text_method("words", "", _STRING_ARRAY),
    ("split", 1): _text_method("split", "s", _STRING_ARRAY, "iconst_m1"),
    ("split", 2): _text_method("split", "si", _STRING_ARRAY),
    ("splitlines", 0): _text_method("lines", "", _STRING_ARRAY),
    ("partition", 1): _text_method("partition", "s", _tuple_of(_STRING)),
    ("rpartition", 1): _text_method("rpartition", "s", _tuple_of(_STRING)),
    ("strip", 1): _text_method("strip", "s"),
    ("lstrip", 0): _text_method("lstrip", "", _STRING, _BLANK),
    ("lstrip", 1): _text_method("lstrip", "s"),
    ("rstrip", 0): _text_method("rstrip", "", _STRING, _BLANK),
    ("rstrip", 1): _text_method("rstrip", "s"),
    ("title", 0): _text_method("title"),
    ("capitalize", 0): _text_method("capitalize"),
    ("isdigit", 0): _text_method("isdigit", "", "Z"),
    ("isalpha", 0): _text_method("isalpha", "", "Z"),
    ("isalnum", 0): _text_method("isalnum", "", "Z"),
    ("isspace", 0): _text_method("isspace", "", "Z"),
    ("isupper", 0): _text_method("isupper", "", "Z"),
    ("islower", 0): _text_method("islower", "", "Z"),
    ("count", 1): _text_method("count", "s", "I"),
    ("index", 1): _text_method("index", "s", "I"),
    ("rfind", 1): _Method("invokevirtual java/lang/String/lastIndexOf(Ljava/lang/String;)I", "s", "I"),
    ("center", 1): _text_method("center", "i", _STRING, _BLANK),
    ("center", 2): _text_method("center", "is"),
    ("ljust", 1): _text_method("ljust", "i", _STRING, _BLANK),
    ("ljust", 2): _text_method("ljust", "is"),
    ("rjust", 1): _text_method("rjust", "i", _STRING, _BLANK),
    ("rjust", 2): _text_method("rjust", "is"),
    ("zfill", 1): _text_method("zfill", "i"),
    ("removeprefix", 1): _text_method("removeprefix", "s"),
    ("removesuffix", 1): _text_method("removesuffix", "s"),
    ("casefold", 0): _Method("invokevirtual java/lang/String/toLowerCase()Ljava/lang/String;", "", _STRING),
    ("encode", 0): _Method(
        _helper("str_encode", _STRING + _STRING, "[B"), "", "[B", 'ldc "utf-8"'
    ),
    ("encode", 1): _Method(_helper("str_encode", _STRING + _STRING, "[B"), "s", "[B"),
}
_BYTES_METHODS = {
    ("partition", 1): _Method(
        _helper("bytes_partition", "[B[B", "[[B"), "b", _tuple_of("[B")
    ),
    ("find", 1): _Method(_helper("bytes_find", "[B[B", "I"), "b", "I"),
    ("startswith", 1): _Method(_helper("bytes_startswith", "[B[B", "Z"), "b", "Z"),
    ("endswith", 1): _Method(_helper("bytes_endswith", "[B[B", "Z"), "b", "Z"),
    ("hex", 0): _Method(_helper("bytes_hex", "[B", _STRING), "", _STRING),
}
_READ_ONLY = frozenset({"index", "count", "copy"})


_UNTYPED_METHODS = {
    "dict[object, object]": "get items keys popitem setdefault update values",
    f"{GROWN_LIST}[object]": "append extend insert reverse sort",
    "str": "capitalize encode endswith find isalnum isalpha isdigit isspace join "
    "lower lstrip partition replace rpartition rstrip split splitlines startswith "
    "strip title upper zfill",
}
"""The methods that only one Python type has. They give an untyped value a type."""


def _typed_receiver(node: ast.expr, name: str) -> ast.expr | None:
    """Return ``cast(T, node)`` when the method ``name`` names the type ``T``."""
    for kind, methods in _UNTYPED_METHODS.items():
        if name not in methods.split():
            continue
        owner, _, inner = kind.partition("[")
        target: ast.expr = ast.Name(owner, ast.Load())
        if inner:
            items: list[ast.expr] = [
                ast.Name("object", ast.Load()) for _ in inner.split(",")
            ]
            sliced = items[0] if len(items) == 1 else ast.Tuple(items, ast.Load())
            target = ast.Subscript(target, sliced, ast.Load())
        made = ast.Call(ast.Name("cast", ast.Load()), [target, node], [])
        for part in (made, made.func, *ast.walk(target)):
            _ = ast.copy_location(part, node)
        return made
    return None


def _joined_item(first: str, second: str) -> str:
    """Return the item type of a set that has items of the two types."""
    if first == "null":
        return second
    if second == "null" or (first == second and not _conflict(first, second)):
        return first
    if _unboxed(first) == _unboxed(second):  # ``int`` and ``int | None``
        return second if first == _unboxed(first) else first
    return _OBJECT


class _ContainersMixin(_CompilerBase):
    def _typed_call(self, node: ast.Call) -> ast.Call:
        """Return ``node`` with a typed receiver, if its receiver has no type."""
        func = node.func
        if not isinstance(func, ast.Attribute) or self._is_type_reference(func.value):
            return node
        if self._is_super_call(func.value) or _is_empty_container(func.value):
            return node
        value = _typed_receiver(func.value, func.attr)
        if value is None or self._type_of(func.value) != _OBJECT:
            return node
        typed = ast.copy_location(ast.Attribute(value, func.attr, func.ctx), func)
        return ast.copy_location(ast.Call(typed, node.args, node.keywords), node)

    def _container_methods(self, receiver: str) -> dict[tuple[str, int], _Method]:
        if receiver == _STRING:
            return _STR_METHODS
        if receiver == "[B":
            return _BYTES_METHODS
        if _list_element(receiver) is not None:
            return _LIST_METHODS
        if receiver == _OBJECT:
            return _OBJECT_METHODS
        if _keys_view(receiver):
            return _VIEW_METHODS
        if _has_entries(receiver) and receiver != _HASH_SET:
            return _ENTRIES_METHODS
        if not _items_of(receiver):
            return {}  # A Java collection keeps its Java methods.
        if receiver == _HASH_SET:
            return _SET_METHODS
        return _DICT_METHODS if receiver in {_LINKED_HASH_MAP, _DICT} else {}

    def _container_call(self, node: ast.Call, *, emit: bool) -> str | None:
        """Lower ``value.method(...)`` for a Python container."""
        func = node.func
        if not isinstance(func, ast.Attribute) or self._is_type_reference(func.value):
            return None
        if self._is_super_call(func.value):
            return None
        receiver = self._receiver_type(func.value)
        value = func.value
        reads = func.attr in _READ_ONLY and receiver.startswith("[")
        if reads and receiver != "[B" and self._sequence_element(receiver) is not None:
            value = _listed(func.value)
            receiver = self._type_of(value)
        methods = self._container_methods(receiver)
        arguments = list(node.args)
        if func.attr == "sort" and _LIST_METHODS is methods:
            return self._sort_call(node, func.value, receiver, emit=emit)
        keywords = node.keywords
        if func.attr == "split":
            order = ["sep", "maxsplit"][len(arguments) :]
            if [item.arg for item in keywords] == order[: len(keywords)]:
                arguments += [item.value for item in keywords]
                keywords = []
        if receiver.startswith("[") and func.attr in GROW_METHODS:
            raise self.error(node, "this list is an array and cannot be changed")
        found = methods.get((func.attr, len(arguments)))
        self._reject_change(node, receiver, func.attr)
        if found is None:
            self._reject_view(node, receiver, func.attr)
        if found is None or keywords:
            return None
        if func.attr == "split" and len(arguments) == 1 and self._literal_str(arguments[0]):
            return None  # ``calls.py`` has a shorter form for a literal.
        return self._finish_container_call(
            func.attr, methods, found, value, receiver, arguments, emit=emit
        )

    def _receiver_type(self, node: ast.expr) -> str:
        """Return the type of ``node``. The items of ``{}`` can have any type."""
        if not _is_empty_container(node):
            return self._type_of(node)
        if _is_empty_kind(node, ast.Dict, "dict"):
            return _map_type(_OBJECT, _OBJECT)
        if _is_empty_kind(node, ast.Set, "set"):
            return _set_type(_OBJECT)
        return _grown_list(_OBJECT)

    def _reject_change(self, node: ast.Call, receiver: str, name: str) -> None:
        """Raise when ``name`` changes a ``frozenset``, or stores a wrong ``None``."""
        frozen = receiver == _HASH_SET and _mark_of(receiver) == "frozen"
        if frozen and name in _CHANGES_SET:
            raise self.error(node, f"frozenset has no {name}()")
        if name == "setdefault" and len(node.args) == 1 and self._is_map(receiver):
            value = _map_items(receiver)[1]
            if value in _BOX_METHODS:
                raise self.error(
                    node,
                    "setdefault() with no default stores None; the dict needs"
                    " values of a type such as int | None",
                )

    def _freeze(self) -> None:
        """Change the collection on the stack to a ``frozenset``."""
        self._instruction(_helper("frozen", _COLLECTION, _SET))

    def _reject_view(self, node: ast.AST, receiver: str, name: str) -> None:
        """Raise when ``name`` is a set method that a dict view does not have."""
        if name not in _NOT_OF_VIEW:
            return
        if _has_entries(receiver) or _keys_view(receiver):
            view = "items" if _has_entries(receiver) else "keys"
            raise self.error(node, f"dict.{view}() has no {name}()")

    def _finish_container_call(
        self,
        name: str,
        methods: dict[tuple[str, int], _Method],
        found: _Method,
        value: ast.expr,
        receiver: str,
        arguments: list[ast.expr],
        *,
        emit: bool,
    ) -> str:
        if (
            name == "extend"
            and _LIST_METHODS is methods
            and len(arguments) == 1
            and _is_empty_kind(arguments[0], ast.List, "list")
        ):
            if emit and not isinstance(value, ast.Name):
                _ = self._expression(value)
                self._instruction("pop")
            return "V"
        result = self._container_result(found, receiver, arguments)
        if emit:
            if _is_empty_container(value):
                _ = self._empty_container(value, receiver)
            else:
                _ = self._expression(value)
            self._emit_container_call(found, receiver, arguments, result)
        return result

    def _sort_call(
        self, node: ast.Call, value: ast.expr, receiver: str, *, emit: bool
    ) -> str:
        """Lower ``items.sort(...)`` with ``sorted(items, ...)``."""
        if node.args:
            raise self.error(node, "sort() takes only key and reverse")
        if not emit:
            return "V"
        held = self._hold_value(value)
        call = ast.Call(ast.Name("sorted", ast.Load()), [held], node.keywords)
        ast.fix_missing_locations(ast.copy_location(call, node))
        _ = self._expression(held)
        self._emit_container_call(
            _LIST_METHODS["sort", 0], receiver, [call], "V"
        )
        return "V"

    def _container_result(
        self, method: _Method, receiver: str, arguments: list[ast.expr]
    ) -> str:
        key, value = _map_items(receiver)
        if method.result == "d":
            return self._default_type(value, arguments[1])
        if method.result == "u":
            other = self._side_item(arguments[0])
            joined = _joined_item(self._item_of(receiver), other)
            return _set_type(joined, _mark_of(receiver))
        results = {
            "pair": _tuple_type((key, value)),
            "x": self._item_of(receiver),
            "k": key,
            "v": value,
            "c": receiver,
            "pop": "V",
            "keys": _Typed("Ljava/util/Set;", (key,)),
            "values": _Typed("Ljava/util/Collection;", (value,)),
            "entries": _Typed("Ljava/util/Set;", (_entry_type(key, value),)),
        }
        if method.result == "?":
            return _optional_descriptor(value)
        return results.get(method.result, method.result)

    def _default_type(self, value: str, default: ast.expr) -> str:
        """Return the type of ``d.get(key, default)``."""
        if _is_empty_container(default):
            return value
        kind = self._type_of(default)
        if value == _OBJECT:
            # The value of an untyped dict has the type of its default.
            return _OBJECT if kind == "null" else kind
        return self._common_type(default, value, kind)

    def _item_of(self, receiver: str) -> str:
        element = self._sequence_element(receiver)
        if element is not None:
            return element
        items = _items_of(receiver)
        return items[0] if len(items) == 1 else _OBJECT

    def _emit_container_call(
        self,
        method: _Method,
        receiver: str,
        arguments: list[ast.expr],
        result: str,
    ) -> None:
        key, value = _map_items(receiver)
        kinds = {
            "x": self._item_of(receiver),
            "k": key,
            "v": value,
            "d": result,
            "i": "I",
            "s": _STRING,
            "b": "[B",
            "c": receiver,
        }
        for letter, argument in zip(method.arguments, arguments, strict=True):
            self._emit_argument(letter, argument, receiver, kinds.get(letter, _OBJECT))
        if method.default:
            self._instruction(method.default)
        self._instruction(method.call)
        if method.result == "pop":
            self._instruction("pop")
        elif method.result == "pair":
            self._emit_pair((key, value), result)
        elif method.result in {"x", "k", "v", "d", "?"}:
            self._restore(result)
        elif receiver == _HASH_SET and _mark_of(result) == "frozen":
            self._freeze()

    def _emit_argument(
        self, letter: str, argument: ast.expr, receiver: str, kind: str
    ) -> None:
        """Push one argument of a container method. ``_Method`` has the letters."""
        held, hashed = self._held_by(receiver)
        if letter == "f":
            self._emit_lookup(argument, held, hashed=hashed)
            return
        if letter == "a":
            self._emit_collection(argument, receiver, any_type=True)
            self._align_sides(receiver, held, self._side_item(argument))
            return
        if letter == "l":
            self._emit_collection(argument, receiver)
        else:
            self._emit_as(argument, kind)
        if letter in "xkvd":
            self._box(kind)
        if hashed and held == _OBJECT:
            self._emit_held_form(letter, argument, receiver)

    def _emit_pair(self, items: tuple[str, str], result: str) -> None:
        """Change the ``[key, value]`` on the stack to a tuple of type ``result``."""
        if result == _OBJECT_ARRAY:
            return
        node = ast.Constant(None, lineno=0, col_offset=0)
        held = self._named_temp(_Typed(_OBJECT_ARRAY, items, fixed=True), node)
        parts: list[ast.expr] = [
            ast.Subscript(held, ast.Constant(index), ast.Load()) for index in (0, 1)
        ]
        made = ast.copy_location(ast.Tuple(parts, ast.Load()), node)
        self._emit_as(ast.fix_missing_locations(made), result)

    def _held_by(self, receiver: str) -> tuple[str, bool]:
        """Return the type of the items or keys, and whether Java hashes them."""
        if self._is_map(receiver):
            return _map_items(receiver)[0], True
        hashed = receiver == _HASH_SET or _keys_view(receiver)
        return self._item_of(receiver), hashed

    def _emit_held_form(self, letter: str, argument: ast.expr, receiver: str) -> None:
        """Give the new keys on the stack the forms that ``receiver`` holds."""
        if letter in "xk":
            self._emit_find_key(self._type_of(argument))
        elif letter in "lc":
            self._emit_align(receiver)

    def _emit_find_key(self, actual: str) -> None:
        """Change the key on the stack to the form that the dict or set below holds.

        Java gives ``1`` and ``1.0`` different hashes, and Python one hash. A
        key of a type ``actual`` that is never a number stays as it is.
        """
        if actual != _OBJECT and not _numeric(_unboxed(actual)):
            return
        self._instruction("dup2")
        self._instruction(_helper("find_key", _OBJECT + _OBJECT, _OBJECT))
        self._instruction("swap")
        self._instruction("pop")

    def _emit_align(self, container: str) -> None:
        """Give the keys on the stack the forms that the dict or set below holds."""
        self._instruction("dup2")
        if self._is_map(container):
            self._instruction(_helper("align_dict", _OBJECT + _DICT, _LINKED_HASH_MAP))
        else:
            self._instruction(_helper("align_set", _OBJECT + _COLLECTION, _SET))
        self._instruction("swap")
        self._instruction("pop")

    def _emit_lookup(self, node: ast.expr, held: str, *, hashed: bool) -> None:
        """Push the item or the key ``node``, to find it among ``held`` values."""
        if self._direct_key(node, held):
            self._emit_as(node, held)
            self._box(held)
            return
        self._emit_as(node, _OBJECT)
        if hashed:
            self._emit_find_key(self._type_of(node))

    def _direct_key(self, node: ast.expr, held: str) -> bool:
        """Return whether ``node`` has the Java type of the ``held`` values."""
        actual = self._type_of(node)
        if _OBJECT in {actual, held}:
            return False
        source, target = _unboxed(actual), _unboxed(held)
        if source == target:
            return True
        if not (_numeric(source) and _numeric(target)):
            return not (_is_tuple(actual) or _is_tuple(held))
        exact = source == "I" and target in {"J", "D"}
        return exact or _wide_literal(node, target) is not None

    def _restore(self, descriptor: str) -> None:
        """Change the ``Object`` on the stack to ``descriptor``."""
        if descriptor in {"J", "F", "D"}:
            _ = self._from_object(descriptor)
        elif descriptor != _OBJECT:
            _ = self._restore_yield_type(descriptor)

    def _emit_as(self, node: ast.expr, wanted: str) -> None:
        """Emit ``node`` for a place of type ``wanted``, or raise an error."""
        actual = self._expression_as(node, wanted)
        if wanted == _OBJECT:
            self._box(actual)
            return
        if actual != wanted and not self._compatible(actual, wanted):
            raise self.error(node, f"value has type {actual}, expected {wanted}")

    def _side_item(self, node: ast.expr) -> str:
        """Return the item type of ``node``, or ``null`` for an empty container."""
        if _is_empty_container(node):
            return "null"
        kind = self._type_of(node)
        hashed = kind == _HASH_SET or _keys_view(kind)
        return self._item_of(kind) if hashed else self._iterated_type(node)

    def _align_sides(self, owner: str, held: str, item: str) -> None:
        """Give the numbers on the stack the forms of the set below, if needed."""
        if item != "null" and (_OBJECT in {held, item} or held != item):
            self._emit_align(owner)

    def _emit_collection(
        self, node: ast.expr, receiver: str, *, any_type: bool = False
    ) -> None:
        """Push a Java collection with the items of ``node``."""
        if _is_empty_container(node):
            self._instruction(
                "invokestatic java/util/Collections/emptyList()Ljava/util/List;"
            )
            return
        kind = self._type_of(node)
        ready = _list_element(kind) is not None or kind == _HASH_SET
        value = node if ready or _keys_view(kind) else _listed(node)
        item = self._item_of(self._type_of(value))
        wanted = self._item_of(receiver)
        if not any_type and wanted not in {item, _OBJECT}:
            raise self.error(node, f"items have type {item}, expected {wanted}")
        _ = self._expression(value)

    def _emit_grown(self, element: str, node: ast.AST) -> None:
        """Copy the array on the stack to an ``ArrayList``."""
        held = self._named_temp(_array_of(element), node)
        _ = self._expression(_listed(held))

    # Items

    def _tuple_position(self, node: ast.Subscript, count: int) -> int:
        position = _literal_int(node.slice)
        if position is None:
            raise self.error(
                node, "a tuple with items of different types needs a literal index"
            )
        if not -count <= position < count:
            raise self.error(node, f"the tuple has {count} items")
        return position % count

    def _emit_tuple_item(self, descriptor: str, position: int) -> str:
        """Replace the tuple on the stack with one of its items."""
        item = (_tuple_items(descriptor) or ())[position]
        if descriptor.startswith("["):
            self._emit_int(position)
            self._instruction("aaload")
        else:
            name = "getValue" if position else "getKey"
            self._instruction(
                f"invokeinterface java/util/Map$Entry/{name}(){_OBJECT} 1"
            )
        self._restore(item)
        return item

    def _special_item_type(self, node: ast.Subscript) -> str | None:
        """Return the type of an item that is not at an array position."""
        if isinstance(node.slice, ast.Slice):
            return None
        container = self._type_of(node.value)
        items = _tuple_items(container)
        if items is not None:
            return items[self._tuple_position(node, len(items))]
        if self._is_map(container):
            return _map_items(container)[1]
        if container == _OBJECT:
            return _OBJECT
        call = self._dunder_call(node.value, "__getitem__", [node.slice])
        return self._type_of(call) if call is not None else None

    def _special_item(self, node: ast.Subscript) -> str | None:
        """Load an item of a tuple, of a dict, or of an untyped value."""
        result = self._special_item_type(node)
        if result is None:
            return None
        call = self._dunder_call(node.value, "__getitem__", [node.slice])
        if call is not None:
            return self._expression(call)
        container = self._expression(node.value)
        items = _tuple_items(container)
        if items is not None:
            return self._emit_tuple_item(
                container, self._tuple_position(node, len(items))
            )
        if container == _OBJECT:
            self._emit_as(node.slice, _OBJECT)
            self._instruction(_helper("item", _OBJECT + _OBJECT, _OBJECT))
            return _OBJECT
        key = _map_items(container)[0]
        self._emit_lookup(node.slice, key, hashed=True)
        self._instruction(_helper("dict_item", _DICT + _OBJECT, _OBJECT))
        self._restore(result)
        return result

    def _is_map(self, descriptor: str) -> bool:
        owner = self._owner_of(descriptor)
        return descriptor == _LINKED_HASH_MAP or (
            bool(owner) and self._related(owner, _MAP, set())
        )

    def _dict_store(self, target: ast.Subscript, value: ast.expr) -> bool:
        """Lower ``d[key] = value``. Return ``False`` when ``d`` is no dict."""
        container = self._type_of(target.value)
        if container == _OBJECT:
            for part in (target.value, target.slice, value):
                self._emit_as(part, _OBJECT)
            self._instruction(_helper("put_item", _OBJECT * 3, "V"))
            return True
        call = self._dunder_call(target.value, "__setitem__", [target.slice, value])
        if call is not None:
            self._statement(ast.copy_location(ast.Expr(call), target))
            return True
        if not self._is_map(container):
            return False
        key, item = _map_items(container)
        self._emit_as(value, item)
        held = self._hold_temp(item if item != _OBJECT else _OBJECT)
        _ = self._expression(target.value)
        self._emit_as(target.slice, key)
        self._box(key)
        if key == _OBJECT:
            self._emit_find_key(self._type_of(target.slice))
        self._load_local(held)
        self._box(item)
        self._instruction(
            f"invokeinterface {_MAP}/put({_OBJECT}{_OBJECT}){_OBJECT} 3"
        )
        self._instruction("pop")
        return True

    def _delete_statement(self, node: ast.Delete) -> None:
        """Lower ``del name``. A deleted local keeps its slot, and loses its name."""
        for target in node.targets:
            if isinstance(target, ast.Name):
                if self.locals.pop(target.id, None) is None:
                    raise self.error(target, f"unknown local {target.id!r}")
                self.list_elements.pop(target.id, None)
                continue
            raise self.error(target, "del accepts a name or one item")

    # Literals for a place that has a type

    def _literal_for(self, node: ast.expr, wanted: str) -> str | None:
        """Emit a container literal with the item types of ``wanted``."""
        if _is_empty_container(node):
            return self._empty_container(node, wanted)
        if isinstance(node, ast.Tuple):
            items = _tuple_items(wanted)
            if items is not None and len(items) == len(node.elts):
                return self._emit_tuple(node, items)
        if isinstance(node, ast.List | ast.Tuple):
            element = self._sequence_element(wanted)
            if element is None or any(isinstance(i, ast.Starred) for i in node.elts):
                return None
            return self._list_for(node, element, wanted)
        if isinstance(node, ast.Dict) and wanted == _LINKED_HASH_MAP:
            return self._with_wanted_items(node, _map_items(wanted))
        if isinstance(node, ast.Set) and wanted == _HASH_SET:
            return self._with_wanted_items(node, (self._item_of(wanted),))
        if isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp):
            return self._comprehension_for(node, wanted)
        return self._tuple_for(node, wanted)

    def _with_wanted_items(self, node: ast.expr, items: tuple[str, ...]) -> str:
        """Emit ``node`` while binding ``wanted_items`` for its lifetime."""
        key = id(node)
        had = key in self.wanted_items
        prev = self.wanted_items.get(key)
        self.wanted_items[key] = items
        try:
            return self._expression(node)
        finally:
            if had and prev is not None:
                self.wanted_items[key] = prev
            else:
                self.wanted_items.pop(key, None)

    def _comprehension_for(
        self, node: ast.ListComp | ast.SetComp | ast.DictComp, wanted: str
    ) -> str | None:
        """Emit a comprehension with the item types of ``wanted``."""
        if isinstance(node, ast.ListComp):
            element = self._sequence_element(wanted)
            items = None if element is None or wanted == "[B" else (element,)
        elif isinstance(node, ast.DictComp):
            items = _map_items(wanted) if wanted == _LINKED_HASH_MAP else None
        else:
            items = (self._item_of(wanted),) if wanted == _HASH_SET else None
        if items is None or _tuple_items(wanted) is not None:
            return None
        return self._fit_list(node, self._with_wanted_items(node, items), wanted)

    def _list_for(
        self, node: ast.List | ast.Tuple, element: str, wanted: str
    ) -> str:
        descriptor = self._with_wanted_items(node, (element,))
        if _list_element(wanted) is not None and _list_element(descriptor) is None:
            self._emit_grown(element, node)
            return wanted
        return descriptor

    def _empty_container(self, node: ast.expr, wanted: str) -> str | None:
        if wanted == _OBJECT:
            text = ast.unparse(node)
            owner = {"{}": "java/util/LinkedHashMap", "set()": "java/util/HashSet"}
            self._new_empty(owner.get(text, "java/util/ArrayList"))
            return wanted
        if _list_element(wanted) is not None:
            self._new_empty("java/util/ArrayList")
            return wanted
        if wanted.startswith("[") and not isinstance(node, ast.Dict):
            element = self._sequence_element(wanted) or _OBJECT
            if self.list_sink is not None and self.list_sink in self.mutable_lists:
                self._new_empty("java/util/ArrayList")
                return _Typed(f"arraylist:{element}", (element,))
            self._emit_int(0)
            self._emit_blank_array(element)
            return wanted
        if wanted == _ARRAY_LIST:
            self._new_empty("java/util/ArrayList")
            return wanted
        if wanted in {_LINKED_HASH_MAP, _HASH_SET}:
            self._new_empty(_internal_name(wanted))
            return wanted
        return None

    def _new_empty(self, owner: str) -> None:
        self._instruction(f"new {owner}")
        self._instruction("dup")
        self._instruction(f"invokespecial {owner}/<init>()V")

    def _emit_tuple(self, node: ast.Tuple, items: tuple[str, ...]) -> str:
        """Push a tuple whose items do not have one type."""
        self._emit_int(len(items))
        self._instruction("anewarray java/lang/Object")
        for index, (value, item) in enumerate(zip(node.elts, items, strict=True)):
            self._instruction("dup")
            self._emit_int(index)
            self._emit_as(value, item)
            self._box(item)
            self._instruction("aastore")
        return _Typed(f"[{_OBJECT}", items, fixed=True)

    def _from_object(self, wanted: str) -> str:
        """Cast the untyped value on the stack to the type of its place."""
        if wanted == "D":
            self._instruction(f"invokestatic py2apk/wide({_OBJECT})D")
            return wanted
        if wanted in _BOX_METHODS and wanted != "Z":
            names = {"I": "int", "J": "long", "F": "float", "D": "double"}
            self._instruction("checkcast java/lang/Number")
            self._instruction(
                f"invokevirtual java/lang/Number/{names[wanted]}Value(){wanted}"
            )
            return wanted
        if wanted == f"[{_OBJECT}":
            self._instruction(_helper("as_array", _OBJECT, f"[{_OBJECT}"))
            return wanted
        element = None if wanted == "[B" else self._sequence_element(wanted)
        number = element in {"J", "F", "D"}
        if element is None or (not number and not wanted.startswith("[")):
            self._restore(wanted)
            return wanted
        return self._typed_list(element, wanted)

    def _typed_list(self, element: str, wanted: str) -> str:
        """Change the untyped list on the stack to a list of ``element``.

        A list from JSON can hold an int and a float, so each item is read
        as the type that the place needs.
        """
        ready = self._label("typed")
        internal = wanted if wanted.startswith("[") else _internal_name(_ARRAY_LIST)
        if _is_tuple(wanted):
            self._instruction(_helper("bare", _OBJECT, _OBJECT))
        if element not in {"J", "F", "D"}:
            self._instruction("dup")
            self._instruction(f"instanceof {internal}")
            self._instruction(f"ifne {ready}")
        self._instruction(_helper("as_array", _OBJECT, f"[{_OBJECT}"))
        source = self._named_temp(f"[{_OBJECT}", ast.Constant(None, lineno=0, col_offset=0))
        _ = self._expression_as(_listed(source), wanted)
        self._instruction(f"{ready}:", indented=False)
        self._instruction(f"checkcast {internal}")
        return wanted

    def _tuple_for(self, node: ast.expr, wanted: str) -> str | None:
        """Emit ``tuple(items)`` with the item type of ``wanted``."""
        if _mark_of(wanted) != "tuple" or not isinstance(node, ast.Call):
            return None
        if ast.unparse(node.func) != "tuple" or len(node.args) != 1:
            return None
        return self._literal_for(node.args[0], wanted)

    # Operators

    def _container_binop(
        self, node: ast.BinOp, left: str, right: str, *, emit: bool
    ) -> str | None:
        """Lower ``+`` and ``*`` on lists, dict ``|``, and the set operators."""
        special = self._special_container_binop(node, left, right, emit=emit)
        if special is not None:
            return special
        if left == right == "[B" and isinstance(node.op, ast.Add):
            if emit:
                _ = self._expression(node.left)
                _ = self._expression(node.right)
                self._instruction(_helper("bytes_concat", "[B[B", "[B"))
            return "[B"
        element = None if left == "[B" else self._sequence_element(left)
        if _is_empty_container(node.left) and right != "[B":
            element = self._sequence_element(right)
        if element is None or not isinstance(node.op, ast.Add):
            return None
        if _is_tuple(left) or _is_tuple(right):
            return self._tuple_sum(node, left, right, emit=emit)
        result = _Typed(f"arraylist:{element}", (element,))
        if emit:
            self._emit_as_list(node.left, result)
            self._emit_as_list(node.right, result)
            self._instruction(_helper("list_concat", _LIST + _LIST, _LIST))
        elif not _is_empty_container(node.right):
            other = self._sequence_element(right)
            if other != element and not _is_empty_container(node.left):
                raise self.error(node, f"cannot add {right} to {left}")
        return result

    def _tuple_sum(
        self, node: ast.BinOp, left: str, right: str, *, emit: bool
    ) -> str:
        """Lower ``+`` on two tuples."""
        if not _is_tuple(left) or not _is_tuple(right):
            raise self.error(node, "a tuple has + only with another tuple")
        first, second = _tuple_items(left), _tuple_items(right)
        one, other = self._item_of(left), self._item_of(right)
        if first is not None and second is not None:
            result = _fixed_tuple((*first, *second))
        elif first == () or second == ():
            result = right if first == () else left
        else:
            alike = one == other and not _conflict(one, other)
            result = _tuple_of(one if alike else _OBJECT)
        if emit:
            element = self._item_of(result)
            self._emit_as_list(node.left, _grown_list(one))
            self._emit_as_list(node.right, _grown_list(other))
            self._instruction(_helper("list_concat", _LIST + _LIST, _LIST))
            self._emit_to_array(element)
        return result

    def _special_container_binop(
        self, node: ast.BinOp, left: str, right: str, *, emit: bool
    ) -> str | None:
        """Handle repetition, and the operators of sets and dicts."""
        if isinstance(node.op, ast.Mult):
            repeated = self._repeated(node, left, right, emit=emit)
            if repeated is not None:
                return repeated
        if self._has_set_side(node, left, right):
            return self._set_binop(node, (left, right), emit=emit)
        if (
            self._is_map(left)
            or self._is_map(right)
            or _is_empty_kind(node.left, ast.Dict, "dict")
            or _is_empty_kind(node.right, ast.Dict, "dict")
        ):
            return self._dict_binop(node, left, right, emit=emit)
        return None

    def _has_set_side(self, node: ast.BinOp, left: str, right: str) -> bool:
        """Return whether one side is a set, ``set()``, or a view of a dict."""
        if any(_is_empty_kind(s, ast.Set, "set") for s in (node.left, node.right)):
            return True
        if type(node.op) in _SET_OPERATORS and any(map(_has_entries, (left, right))):
            return True
        return any(kind == _HASH_SET or _keys_view(kind) for kind in (left, right))

    def _check_set_sides(self, node: ast.BinOp, kinds: tuple[str, str]) -> None:
        """Raise when a side of a set operator has the wrong type."""
        if type(node.op) not in _SET_OPERATORS:
            raise self.error(node, "a set has the operators |, &, -, and ^")
        if any(_keys_view(kind) or _has_entries(kind) for kind in kinds):
            return
        for side, kind in zip((node.left, node.right), kinds, strict=True):
            if kind != _HASH_SET and not _is_empty_kind(side, ast.Set, "set"):
                raise self.error(
                    side, "a set operator needs a set or d.keys() on each side"
                )

    def _set_binop(
        self, node: ast.BinOp, kinds: tuple[str, str], *, emit: bool
    ) -> str:
        """Lower ``|``, ``&``, ``-``, and ``^`` on sets and ``d.keys()``."""
        self._check_set_sides(node, kinds)
        name = _SET_OPERATORS[type(node.op)]
        first, second = self._side_item(node.left), self._side_item(node.right)
        if first == second == "null":
            raise self.error(node, "two empty sets do not show the type of the items")
        if emit:
            self._emit_set_side(node.left, kinds[0])
            self._emit_set_side(node.right, kinds[1])
            if first != "null":
                self._align_sides(_HASH_SET, first, second)
            self._instruction(_helper(f"set_{name}", _SET_AND_ITEMS, _SET))
        frozen = kinds[0] == _HASH_SET and _mark_of(kinds[0]) == "frozen"
        mark = "frozen" if frozen else ""
        if emit and frozen:
            self._freeze()
        keeps_left = isinstance(node.op, ast.Sub | ast.BitAnd) and first != "null"
        return _set_type(first if keeps_left else _joined_item(first, second), mark)

    def _emit_set_side(self, node: ast.expr, kind: str) -> None:
        """Push one side of a set operator as a ``java.util.Set``."""
        if _is_empty_container(node):
            self._instruction(
                "invokestatic java/util/Collections/emptySet()Ljava/util/Set;"
            )
            return
        if kind != _HASH_SET and not _keys_view(kind):
            made = _listed(node)
            node = ast.copy_location(ast.SetComp(made.elt, made.generators), node)
        _ = self._expression(node)

    def _dict_binop(
        self, node: ast.BinOp, left: str, right: str, *, emit: bool
    ) -> str:
        """Lower ``d1 | d2`` and reject other operators or non-dict operands."""
        if not isinstance(node.op, ast.BitOr):
            raise self.error(node, "a dict only supports the | merge operator")
        left_empty = _is_empty_kind(node.left, ast.Dict, "dict")
        right_empty = _is_empty_kind(node.right, ast.Dict, "dict")
        left_map = self._is_map(left)
        right_map = self._is_map(right)
        if not (left_map or left_empty) or not (right_map or right_empty):
            raise self.error(
                node, f"cannot merge {left} and {right}; | on dict needs two dicts"
            )
        if left_empty and right_empty:
            raise self.error(
                node,
                "an empty dict has no key or value type; write its type, "
                "as in `items: dict[str, int] = {}`",
            )
        operands: list[ast.expr] = []
        types: list[str] = []
        if not left_empty:
            operands.append(node.left)
            types.append(left)
        if not right_empty:
            operands.append(node.right)
            types.append(right)
        if all(kind == _LINKED_HASH_MAP for kind in types):
            merged = ast.copy_location(
                ast.Dict([None] * len(operands), operands), node
            )
            return self._expression(merged) if emit else self._type_of(merged)
        return self._merge_maps(node, operands, types, emit=emit)

    def _merge_maps(
        self,
        node: ast.BinOp,
        operands: list[ast.expr],
        types: list[str],
        *,
        emit: bool,
    ) -> str:
        """Merge one or two ``java.util.Map`` operands into a new ``LinkedHashMap``."""
        key_type, value_type = _map_items(types[0])
        for kind in types[1:]:
            other_key, other_value = _map_items(kind)
            key_type = self._join_map_type(node, key_type, other_key, is_key=True)
            value_type = self._join_map_type(
                node, value_type, other_value, is_key=False
            )
        if emit:
            self._instruction("new java/util/LinkedHashMap")
            self._instruction("dup")
            self._instruction("invokespecial java/util/LinkedHashMap/<init>()V")
            for operand in operands:
                self._instruction("dup")
                _ = self._expression(operand)
                if key_type == _OBJECT:
                    self._emit_align(_LINKED_HASH_MAP)
                self._instruction(
                    "invokevirtual java/util/LinkedHashMap/putAll(Ljava/util/Map;)V"
                )
        return _map_type(key_type, value_type)

    def _join_map_type(
        self, node: ast.AST, known: str, current: str, *, is_key: bool
    ) -> str:
        if known == current:
            return current
        try:
            return self._common_type(node, known, current)
        except JasminCompilerError:
            if is_key:
                raise self.error(node, "a dict needs one key type") from None
            return _OBJECT

    def _emit_as_list(self, node: ast.expr, wanted: str) -> None:
        if _is_empty_container(node) or _list_element(self._type_of(node)) is not None:
            self._emit_as(node, wanted)
            return
        _ = self._expression(_listed(node))

    def _repeated(
        self, node: ast.BinOp, left: str, right: str, *, emit: bool
    ) -> str | None:
        """Lower ``"ab" * 2`` and ``[0] * n``."""
        value, count = node.left, node.right
        if self._counts(left):
            value, count, left, right = count, value, right, left
        if not self._counts(right):
            return None
        if left == _STRING:
            if emit:
                _ = self._expression(value)
                _ = self._number(count)
                self._instruction(_helper("str_repeat", _STRING + "I", _STRING))
            return _STRING
        element = None if left == "[B" else self._sequence_element(left)
        if element is None:
            return None
        result = _Typed(f"arraylist:{element}", (element,))
        if emit:
            self._emit_as_list(value, result)
            _ = self._number(count)
            self._instruction(_helper("list_repeat", _LIST + "I", _LIST))
        if _is_tuple(left):
            if emit:
                self._emit_to_array(element)
            return _tuple_of(element)
        return result

    def _counts(self, descriptor: str) -> bool:
        return descriptor in {"I", "Z"}

    # Loops

    def _iterable_item(self, descriptor: str) -> str | None:
        """Return the item type of a Java collection, map, or iterator."""
        if self._is_map(descriptor):
            return _map_items(descriptor)[0]
        owner = self._owner_of(descriptor)
        if not owner or _list_element(descriptor) is not None:
            return None
        items = _items_of(descriptor)
        if owner == "java/util/Iterator":
            return items[0] if items else None
        if descriptor != _HASH_SET and not self._related(
            owner, "java/lang/Iterable", set()
        ):
            return None
        return items[0] if items else _OBJECT

    def _for_iterable(self, node: ast.For, descriptor: str, element: str) -> None:
        """Loop over the Java collection on the stack."""
        if self._is_map(descriptor):
            self._instruction(f"invokeinterface {_MAP}/keySet()Ljava/util/Set; 1")
        if self._owner_of(descriptor) != "java/util/Iterator":
            self._instruction(
                "invokeinterface java/lang/Iterable/iterator()Ljava/util/Iterator; 1"
            )
        iterator = self._cursor_name("it")
        self._keep(iterator, "Ljava/util/Iterator;", node)
        test = self._label("for")
        end = self._label("endfor")
        after = self._label("break") if node.orelse else end
        self._instruction(f"{test}:", indented=False)
        self._load_local(iterator)
        self._instruction("invokeinterface java/util/Iterator/hasNext()Z 1")
        self._instruction(f"ifeq {end}")
        self._load_local(iterator)
        self._instruction(f"invokeinterface java/util/Iterator/next(){_OBJECT} 1")
        self._restore(element)
        with self._nested_scope():
            self._store_for_target(node, node.target, element)
            self.loops.append((test, after))
            try:
                self._statements(node.body)
            finally:
                self.loops.pop()
        self._instruction(f"goto {test}")
        self._instruction(f"{end}:", indented=False)
        if node.orelse:
            with self._nested_scope():
                self._statements(node.orelse)
        if node.orelse:
            self._instruction(f"{after}:", indented=False)

    def _each(
        self, node: ast.AST, held: ast.expr, name: str, body: list[ast.stmt]
    ) -> None:
        """Run ``body`` for each item of ``held``, inside an expression."""
        loop = _InnerFor(ast.Name(name, ast.Store()), held, body, [])
        for made in ast.walk(loop):
            if getattr(made, "lineno", None) is None:
                _ = ast.copy_location(made, node)
        with self._inner_scope():
            self._statement(loop)

    def _comprehension_type(self, kind: type[ast.expr], items: tuple[str, ...]) -> str:
        if kind is ast.DictComp:
            return _map_type(items[0], items[1])
        if kind is ast.SetComp:
            return _set_type(items[0])
        return _Typed(f"arraylist:{items[0]}", (items[0],))
