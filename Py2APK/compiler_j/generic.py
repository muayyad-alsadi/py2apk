"""JVM descriptors that also keep the Python item types.

Java erases ``dict[str, int]`` to ``LinkedHashMap``. A ``_Typed`` descriptor
is the plain JVM text in each comparison, and it also has the item types. Any
text operation on it gives plain text, so the item types are then unknown.
"""

from __future__ import annotations

import ast
from collections.abc import Callable

_OBJECT = "Ljava/lang/Object;"
_LINKED_HASH_MAP = "Ljava/util/LinkedHashMap;"
_HASH_SET = "Ljava/util/HashSet;"
_MAP_ENTRY = "Ljava/util/Map$Entry;"
_OBJECT_ARRAY = "[Ljava/lang/Object;"
_TUPLE = "Lpy2apk/Tuple;"
"""A tuple that is an ``object``, a key, or an item. Other tuples are arrays."""


GROWN_LIST = "$grown"
"""The annotation name of a list field that the class changes."""


class _Typed(str):
    """A descriptor with the types of its items.

    ``mark`` is ``frozen`` for a ``frozenset``, and ``tuple`` for a tuple whose
    items have one type. Java has the same class for a set, and for a list. A
    ``fixed`` type is a tuple too, with one type for each item.
    """

    __slots__ = ("fixed", "items", "mark")
    items: tuple[str, ...]
    fixed: bool
    mark: str

    def __new__(
        cls, jvm: str, items: tuple[str, ...], fixed: bool = False, mark: str = ""
    ) -> _Typed:
        made = super().__new__(cls, jvm)
        made.items = items
        made.fixed = fixed
        made.mark = mark
        return made


def _items_of(descriptor: str) -> tuple[str, ...]:
    """Return the known item types of a container."""
    if not isinstance(descriptor, _Typed) or descriptor.fixed:
        return ()
    return descriptor.items


def _tuple_items(descriptor: str) -> tuple[str, ...] | None:
    """Return the types of a tuple whose items do not have one type."""
    if isinstance(descriptor, _Typed) and descriptor.fixed:
        return descriptor.items
    return None


def _tuple_type(items: tuple[str, ...]) -> str:
    """Return an array for one item type, and ``Object[]`` for more."""
    if len(set(items)) == 1:
        return _tuple_of(items[0])
    return _fixed_tuple(items)


def _fixed_tuple(items: tuple[str, ...]) -> str:
    return _Typed(_OBJECT_ARRAY, items, fixed=True)


def _mixed_list(items: tuple[str, ...]) -> str:
    """Return the type of a list whose items keep their own types."""
    return _Typed(_OBJECT_ARRAY, items, fixed=True, mark="list")


def _tuple_of(element: str) -> str:
    """Return the type of ``tuple[element, ...]``."""
    return _Typed(f"[{_stored(element)}", (element,), mark="tuple")


def _is_tuple(descriptor: str) -> bool:
    """Return whether ``descriptor`` is a tuple, or one item of ``dict.items()``."""
    if not isinstance(descriptor, _Typed):
        return False
    return descriptor.mark == "tuple" or (descriptor.fixed and not descriptor.mark)


def _stored(element: str) -> str:
    """Return the Java type that an array has for an ``element``."""
    is_array = element.startswith("[")
    return _TUPLE if is_array and _is_tuple(element) else element


def _array_of(element: str) -> str:
    text = f"[{_stored(element)}"
    return _Typed(text, (element,)) if isinstance(element, _Typed) else text


def _grown_list(element: str) -> str:
    """Return the type of a list in an ``ArrayList``."""
    return _Typed(f"arraylist:{element}", (element,))


def _map_type(key: str, value: str) -> str:
    return _Typed(_LINKED_HASH_MAP, (key, value))


def _set_type(item: str, mark: str = "") -> str:
    return _Typed(_HASH_SET, (item,), mark=mark)


def _mark_of(descriptor: str) -> str:
    """Return ``frozen``, ``tuple``, or an empty string. See ``_Typed``."""
    return descriptor.mark if isinstance(descriptor, _Typed) else ""


def _entry_type(key: str, value: str) -> str:
    """Return the type of one item of ``dict.items()``."""
    return _Typed(_MAP_ENTRY, (key, value), fixed=True)


def _has_entries(descriptor: str) -> bool:
    """Return whether ``descriptor`` is ``dict.items()``, or a set of its items."""
    return _items_of(descriptor) == (_MAP_ENTRY,)


def _keys_view(descriptor: str) -> bool:
    """Return whether ``descriptor`` is ``dict.keys()``. It is not a ``HashSet``."""
    known = len(_items_of(descriptor)) == 1 and not _has_entries(descriptor)
    return descriptor == "Ljava/util/Set;" and known


def _view_name(descriptor: str) -> str:
    """Return the name that Python prints for a view of a dict."""
    if descriptor == "Ljava/util/Collection;" and len(_items_of(descriptor)) == 1:
        return "dict_values"
    if descriptor != "Ljava/util/Set;":
        return ""
    if _has_entries(descriptor):
        return "dict_items"
    return "dict_keys" if _keys_view(descriptor) else ""


def _map_items(descriptor: str) -> tuple[str, str]:
    """Return the key and value types of a ``dict``."""
    items = _items_of(descriptor)
    return (items[0], items[1]) if len(items) == 2 else (_OBJECT, _OBJECT)


def _conflict(actual: str, wanted: str) -> bool:
    """Return whether two containers have item types that do not agree."""
    if not isinstance(actual, _Typed) or not isinstance(wanted, _Typed):
        return False
    if str(actual) != str(wanted) or len(actual.items) != len(wanted.items):
        return False
    if (actual.mark == "frozen") != (wanted.mark == "frozen"):
        return True
    return any(
        _OBJECT not in {left, right} and (left != right or _conflict(left, right))
        for left, right in zip(actual.items, wanted.items, strict=True)
    )


def _is_empty_container(node: ast.expr) -> bool:
    """Return whether ``node`` is ``[]``, ``{}``, ``list()``, ``dict()``, or ``set()``."""
    if isinstance(node, ast.List):
        return not node.elts
    if isinstance(node, ast.Dict):
        return not node.keys
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"list", "dict", "set"}
        and not node.args
        and not node.keywords
    )


def is_constant_value(node: ast.expr | None) -> bool:
    """Return whether ``node`` is a literal, or a container of literals."""
    if isinstance(node, ast.UnaryOp):
        return isinstance(node.op, ast.USub) and is_constant_value(node.operand)
    if isinstance(node, ast.List | ast.Tuple | ast.Set):
        return all(is_constant_value(item) for item in node.elts)
    if isinstance(node, ast.Dict):
        parts = [*node.keys, *node.values]
        return all(is_constant_value(item) for item in parts)
    return isinstance(node, ast.Constant)


_BARE = {
    "dict": _map_type(_OBJECT, _OBJECT),
    "set": _set_type(_OBJECT),
    "frozenset": _set_type(_OBJECT, "frozen"),
    "list": _OBJECT_ARRAY,
    "tuple": _tuple_of(_OBJECT),
    "object": _OBJECT,
    "Any": _OBJECT,
}


_ONE_ITEM: dict[str, Callable[[str], str]] = {
    "list": _array_of,
    GROWN_LIST: lambda item: _Typed("Ljava/util/ArrayList;", (item,)),
    "set": _set_type,
    "frozenset": lambda item: _set_type(item, "frozen"),
}


def _container_type(
    node: ast.expr, read: Callable[[ast.expr], str]
) -> str | None:
    """Return the type that a container annotation names."""
    if isinstance(node, ast.Name):
        return _BARE.get(node.id)
    if not isinstance(node, ast.Subscript) or not isinstance(node.value, ast.Name):
        return None
    inner = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
    name = node.value.id
    made = _ONE_ITEM.get(name) if len(inner) == 1 else None
    if made is not None:
        return made(read(inner[0]))
    if name == "dict" and len(inner) == 2:
        return _map_type(read(inner[0]), read(inner[1]))
    if name != "tuple":
        return None
    last = inner[-1] if len(inner) == 2 else None
    if isinstance(last, ast.Constant) and last.value is Ellipsis:
        return _tuple_of(read(inner[0]))
    if isinstance(node.slice, ast.Tuple) and not node.slice.elts:
        return _fixed_tuple(())
    return _tuple_type(tuple(read(item) for item in inner))
