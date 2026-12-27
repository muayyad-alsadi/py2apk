"""The one table of what builtins and container methods return.

``infer.py`` reads it to write a type that the source leaves out. The Jasmin
writer reads it to make the Java call. So the two cannot give two answers.
"""

from __future__ import annotations

from dataclasses import dataclass

from Py2APK.compiler_j.generic import _OBJECT, _OBJECT_ARRAY, GROWN_LIST, _tuple_of
from Py2APK.compiler_j.types import (
    _HASH_SET,
    _LINKED_HASH_MAP,
    _STRING,
    _STRING_ARRAY,
)

BUILTIN_RESULTS = {
    "all": "Z",
    "any": "Z",
    "bool": "Z",
    "callable": "Z",
    "chr": _STRING,
    "float": "F",
    "format": _STRING,
    "int": "I",
    "isinstance": "Z",
    "len": "I",
    "ord": "I",
    "repr": _STRING,
    "str": _STRING,
}
"""The builtins that return one type for all arguments."""

OTHER_RESULTS = {
    "str": {
        "endswith": "Z",
        "find": "I",
        "format": _STRING,
        "format_map": _STRING,
        "join": _STRING,
        "lower": _STRING,
        "replace": _STRING,
        "startswith": "Z",
        "strip": _STRING,
        "upper": _STRING,
    },
    "bytes": {"decode": _STRING},
}
"""The methods that are not in the tables below. Java has them, or a processor
lowers them. Any number of arguments gives the same type."""

_MAP = "java/util/Map"
_LIST = "Ljava/util/ArrayList;"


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


def method_result(kind: str, name: str, count: int) -> str:
    """Return the ``result`` of the method ``name`` with ``count`` arguments.

    ``kind`` is the name of the Python type. The answer is empty when the table
    does not have the method.
    """
    other = OTHER_RESULTS.get(kind, {}).get(name)
    if other is not None:
        return other
    if kind == "tuple" and name not in {"count", "index"}:
        return ""
    found = _METHODS_OF.get(kind, {}).get((name, count))
    return "" if found is None else found.result


_METHODS_OF: dict[str, dict[tuple[str, int], _Method]] = {
    "str": _STR_METHODS,
    "bytes": _BYTES_METHODS,
    "list": _LIST_METHODS,
    GROWN_LIST: _LIST_METHODS,
    "tuple": _LIST_METHODS,
    "set": _SET_METHODS,
    "frozenset": _SET_METHODS,
    "dict": _DICT_METHODS,
    "keys": _VIEW_METHODS,
}
