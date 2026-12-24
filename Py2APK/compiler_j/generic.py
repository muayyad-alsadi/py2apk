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


GROWN_LIST = "$grown"
"""The annotation name of a list field that the class changes."""


class _Typed(str):
    """A descriptor with the types of its items."""

    __slots__ = ("fixed", "items")
    items: tuple[str, ...]
    fixed: bool

    def __new__(cls, jvm: str, items: tuple[str, ...], fixed: bool = False) -> _Typed:
        made = super().__new__(cls, jvm)
        made.items = items
        made.fixed = fixed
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
        return _array_of(items[0])
    return _Typed(_OBJECT_ARRAY, items, fixed=True)


def _array_of(element: str) -> str:
    text = f"[{element}"
    return _Typed(text, (element,)) if isinstance(element, _Typed) else text


def _grown_list(element: str) -> str:
    """Return the type of a list in an ``ArrayList``."""
    return _Typed(f"arraylist:{element}", (element,))


def _map_type(key: str, value: str) -> str:
    return _Typed(_LINKED_HASH_MAP, (key, value))


def _set_type(item: str) -> str:
    return _Typed(_HASH_SET, (item,))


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
    "list": _OBJECT_ARRAY,
    "tuple": _OBJECT_ARRAY,
    "object": _OBJECT,
    "Any": _OBJECT,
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
    if name == "list" and len(inner) == 1:
        return _array_of(read(inner[0]))
    if name == GROWN_LIST and len(inner) == 1:
        return _Typed("Ljava/util/ArrayList;", (read(inner[0]),))
    if name == "set" and len(inner) == 1:
        return _set_type(read(inner[0]))
    if name == "dict" and len(inner) == 2:
        return _map_type(read(inner[0]), read(inner[1]))
    if name != "tuple":
        return None
    last = inner[-1] if len(inner) == 2 else None
    if isinstance(last, ast.Constant) and last.value is Ellipsis:
        return _array_of(read(inner[0]))
    return _tuple_type(tuple(read(item) for item in inner))
