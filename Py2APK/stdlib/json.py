"""Minimal JSON stub for basic dataclasses and primitives.

The compiler lowers ``json.dumps`` and ``from json import dumps``
directly to ``org.json.JSONObject`` calls. This file shadows CPython's
``json`` package and compiles cleanly in ``stdlib_cache``.
"""

from java.lang import Object


def dumps(obj: Object) -> str:
    _ = obj
    return ""
