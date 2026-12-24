"""Tests for default parameter values on project functions, methods, and constructors."""

from __future__ import annotations

import ast
import subprocess
import tempfile
import unittest
from pathlib import Path

from _compile_helpers import (
    _alias_catalog,
    _assert_rejected_compile_cases,
    _compiled_with_stdlib_outputs,
    _run_verified_class,
)
from test_print_call_and_bytes_text import _find_jvm_tools

from Py2APK.cli_compile import compile_project
from Py2APK.compiler_j import JasminCompilerError, compile_py2j, index_project_types
from Py2APK.compiler_j.types import _dataclass_default_constant
from Py2APK.jar_index import JarCatalog
from Py2APK.stdlib_cache import ensure_stdlib_jasmin


def _compile_multi(files: dict[str, str]) -> dict[str, str]:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        src = root / "src"
        src.mkdir()
        for rel, content in files.items():
            path = src / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            _ = path.write_text(content, encoding="utf-8")
        db = root / "jars.db"
        _alias_catalog(db)
        project = index_project_types(src)
        catalog = JarCatalog(db)
        outputs: dict[str, str] = {}
        try:
            for rel in files:
                source = src / rel
                out = root / "out" / Path(rel).with_suffix(".j")
                written = compile_py2j(source, out, catalog, project)
                for path in written:
                    outputs[path.name] = path.read_text(encoding="utf-8")
        finally:
            catalog.close()
        return outputs


_POSITIVE_CASES: dict[str, tuple[str, tuple[str, ...]]] = {
    "fn_positional_omit_one": (
        "def add(a: int, b: int = 10) -> int:\n"
        "    return a + b\n\n"
        "def run() -> int:\n"
        "    return add(5)\n",
        ("iconst_5", "bipush 10", "invokestatic Host/add(II)I"),
    ),
    "fn_positional_omit_multiple": (
        'def fmt(a: int, b: int = 2, c: str = "ok") -> str:\n'
        '    return f"{a}:{b}:{c}"\n\n'
        "def run() -> str:\n"
        "    return fmt(1)\n",
        ("iconst_1", "iconst_2", 'ldc "ok"', "invokestatic Host/fmt(IILjava/lang/String;)Ljava/lang/String;"),
    ),
    "fn_keyword_omit_and_earlier_default": (
        'def fmt(a: int, b: int = 7, c: str = "def") -> str:\n'
        '    return f"{a}:{b}:{c}"\n\n'
        "def run() -> str:\n"
        '    return fmt(3, c="hi")\n',
        ("iconst_3", "bipush 7", 'ldc "hi"', "invokestatic Host/fmt(IILjava/lang/String;)Ljava/lang/String;"),
    ),
    "fn_all_keywords_omit_trailing": (
        'def fmt(a: int, b: bool = False, c: float = -1.5) -> int:\n'
        "    return a\n\n"
        "def run() -> int:\n"
        "    return fmt(a=4)\n",
        ("iconst_4", "iconst_0", "ldc -1.5", "invokestatic Host/fmt(IZF)I"),
    ),
    "fn_negative_int_and_int_to_float_default": (
        "def calc(a: int = -3, b: float = 2, flag: bool = True) -> float:\n"
        "    return b\n\n"
        "def run() -> float:\n"
        "    return calc()\n",
        ("bipush -3", "ldc 2.0", "iconst_1", "invokestatic Host/calc(IFZ)F"),
    ),
    "method_defaults_positional_and_keyword": (
        "class Greeter:\n"
        '    def greet(self, name: str, times: int = 2, bang: bool = False) -> str:\n'
        '        return f"{name}:{times}"\n\n'
        "    def run(self) -> str:\n"
        '        first = self.greet("a")\n'
        '        return self.greet("b", bang=True)\n',
        ("iconst_2", "iconst_0", "iconst_1", "invokevirtual Greeter/greet(Ljava/lang/String;IZ)Ljava/lang/String;"),
    ),
    "dataclass_regression": (
        "from dataclasses import dataclass\n\n"
        "@dataclass\n"
        "class Config:\n"
        "    host: str\n"
        "    port: int = 8080\n"
        "    tls: bool = True\n\n"
        "def make() -> Config:\n"
        '    return Config("example.com", tls=False)\n',
        ('ldc "example.com"', "sipush 8080", "iconst_0", "invokespecial Host/Config/<init>(Ljava/lang/String;IZ)V"),
    ),
}


_WRAPPER_CASES: dict[str, tuple[str, tuple[str, ...]]] = {
    "async_function_default": (
        "async def fetch(x: int, step: int = 5) -> int:\n"
        "    return x + step\n\n"
        "async def run() -> int:\n"
        "    a = await fetch(1)\n"
        "    b = await fetch(x=2)\n"
        "    return a + b\n",
        ("iconst_1", "iconst_5", "invokestatic Host/fetch(II)Lpy2apk/Promise;"),
    ),
    "generator_function_default": (
        "def count(start: int, limit: int = 3) -> int:\n"
        "    i = start\n"
        "    while i < limit:\n"
        "        yield i\n"
        "        i = i + 1\n\n"
        "def run() -> int:\n"
        "    total = 0\n"
        "    for n in count(0):\n"
        "        total = total + n\n"
        "    return total\n",
        ("iconst_0", "iconst_3", "invokestatic Host/count(II)LHost$gen$1;"),
    ),
    "async_generator_function_default": (
        "async def aseq(start: int, limit: int = 4) -> int:\n"
        "    i = start\n"
        "    while i < limit:\n"
        "        yield i\n"
        "        i = i + 1\n\n"
        "async def run() -> int:\n"
        "    total = 0\n"
        "    async for n in aseq(1):\n"
        "        total = total + n\n"
        "    return total\n",
        ("iconst_1", "iconst_4", "invokestatic Host/aseq(II)LHost$agen$1;"),
    ),
    "contextmanager_function_default": (
        "from contextlib import contextmanager\n\n"
        "@contextmanager\n"
        "def resource(base: int, delta: int = 9) -> int:\n"
        "    yield base + delta\n\n"
        "def run() -> int:\n"
        "    with resource(1) as v:\n"
        "        return v\n",
        ("iconst_1", "bipush 9", "invokestatic Host/resource(II)LHost$cm$1;"),
    ),
    "contextmanager_method_default": (
        "from contextlib import contextmanager\n\n"
        "class Pool:\n"
        "    @contextmanager\n"
        "    def open(self, tag: str, retries: int = 3) -> str:\n"
        "        yield tag\n\n"
        "    def run(self) -> str:\n"
        '        with self.open("db") as value:\n'
        "            return value\n",
        ('ldc "db"', "iconst_3", "invokevirtual Pool/open(Ljava/lang/String;I)LPool$cm$1;"),
    ),
}


_REJECTION_CASES: dict[str, str] = {
    "mutable_list_default": "def f(x: list[int] = []) -> int:\n    return 0\n",
    "container_tuple_default": "def f(x: int = (1, 2)) -> int:\n    return x\n",
    "bytes_default": "def f(x: bytes = b'hi') -> int:\n    return 0\n",
    "none_default": "def f(x: str = None) -> str:\n    return x\n",
    "float_as_long_default": "def f(x: long = 1.5) -> long:\n    return x\n",
    "str_as_double_default": "def f(x: double = '1') -> double:\n    return x\n",
    "class_descriptor_default": (
        "from java.lang import StringBuilder\n"
        "def f(x: StringBuilder = 'a') -> int:\n"
        "    return 0\n"
    ),
    "bool_as_int_default": "def f(x: int = True) -> int:\n    return x\n",
    "neg_bool_as_int_default": "def f(x: int = -True) -> int:\n    return x\n",
    "int_as_bool_default": "def f(x: bool = 1) -> bool:\n    return x\n",
    "str_as_int_default": "def f(x: int = '1') -> int:\n    return x\n",
    "int_as_str_default": "def f(x: str = 1) -> str:\n    return x\n",
    "float_as_int_default": "def f(x: int = 1.5) -> int:\n    return x\n",
    "default_on_self": (
        "class Bad:\n"
        "    def m(self = 1) -> None:\n"
        "        return\n"
    ),
    "unannotated_vararg": "def f(*args) -> int:\n    return 0\n",
    "unannotated_kwarg": "def f(**kwargs) -> int:\n    return 0\n",
    "missing_required_kwonly": (
        "def f(a: int = 1, *, b: int) -> int:\n    return a + b\n"
        "def run() -> int:\n    return f()\n"
    ),
    "posonly_passed_as_keyword": (
        "def f(a: int, /, b: int) -> int:\n    return a + b\n"
        "def run() -> int:\n    return f(a=1, b=2)\n"
    ),
    "starred_function_value": (
        "from typing import Callable\n"
        "def f(a: int, b: int) -> int:\n    return a + b\n"
        "def run(xs: list[int]) -> int:\n"
        "    fn: Callable[[int, int], int] = f\n"
        "    return fn(*xs)\n"
    ),
    "double_star_without_kwarg": (
        "def f(a: int) -> int:\n    return a\n"
        "def run(d: dict[str, int]) -> int:\n    return f(**d)\n"
    ),
    "missing_required_positional": (
        "def f(a: int, b: int = 2) -> int:\n"
        "    return a + b\n\n"
        "def run() -> int:\n"
        "    return f()\n"
    ),
    "missing_required_keyword": (
        "def f(a: int, b: int = 2) -> int:\n"
        "    return a + b\n\n"
        "def run() -> int:\n"
        "    return f(b=3)\n"
    ),
    "extra_positional_arg": (
        "def f(a: int, b: int = 2) -> int:\n"
        "    return a + b\n\n"
        "def run() -> int:\n"
        "    return f(1, 2, 3)\n"
    ),
    "unknown_keyword": (
        "def f(a: int, b: int = 2) -> int:\n"
        "    return a + b\n\n"
        "def run() -> int:\n"
        "    return f(1, c=3)\n"
    ),
    "duplicate_keyword": (
        "def f(a: int, b: int = 2) -> int:\n"
        "    return a + b\n\n"
        "def run() -> int:\n"
        "    return f(1, b=2, b=3)\n"
    ),
    "keyword_positional_overlap": (
        "def f(a: int, b: int = 2) -> int:\n"
        "    return a + b\n\n"
        "def run() -> int:\n"
        "    return f(1, a=2)\n"
    ),
    "java_method_omit_arg": (
        "def run(s: str) -> str:\n"
        "    return s.substring()\n"
    ),
    "lambda_unannotated_default": (
        "def run() -> None:\n"
        "    fn = lambda x=1: x\n"
    ),
    "function_value_keyword_call": (
        "from typing import Callable\n"
        "def add(a: int, b: int = 2) -> int:\n"
        "    return a + b\n"
        "def run() -> int:\n"
        "    fn: Callable[[int, int], int] = add\n"
        "    return fn(1, b=2)\n"
    ),
}


_REJECTION_MESSAGES: dict[str, str] = {
    "mutable_list_default": "default for parameter 'x': unsupported default parameter type [I",
    "container_tuple_default": "default for parameter 'x': default parameter value must be a literal constant",
    "bytes_default": "default for parameter 'x': unsupported default parameter type [B",
    "none_default": "default for parameter 'x': None default parameter values are unsupported",
    "float_as_long_default": "default for parameter 'x': default literal does not match parameter type J",
    "str_as_double_default": "default for parameter 'x': default literal does not match parameter type D",
    "class_descriptor_default": "unsupported default parameter type Ljava/lang/StringBuilder;",
    "bool_as_int_default": "default for parameter 'x': bool literal does not match parameter type I",
    "neg_bool_as_int_default": "default for parameter 'x': bool literal does not match parameter type I",
    "int_as_bool_default": "default for parameter 'x': default value for bool parameter must be a bool literal",
    "str_as_int_default": "default for parameter 'x': default literal does not match parameter type I",
    "int_as_str_default": "default for parameter 'x': default value for str parameter must be a str literal",
    "float_as_int_default": "default for parameter 'x': default literal does not match parameter type I",
    "default_on_self": "Host.py:2: default value on 'self' is unsupported",
    "unannotated_vararg": "requires a type annotation",
    "unannotated_kwarg": "requires a type annotation",
    "missing_required_kwonly": "missing argument for parameter 'b'",
    "posonly_passed_as_keyword": "positional-only argument 'a' passed as keyword",
    "starred_function_value": "cannot tell how many arguments the star gives",
    "double_star_without_kwarg": "unpacked keyword arguments are unsupported",
    # The arity texts match calls to functions that have no defaults.
    "missing_required_positional": "Host.py:5: unsupported builtin f",
    "missing_required_keyword": "missing argument for parameter 'a'",
    "extra_positional_arg": "Host.py:5: unsupported builtin f",
    "unknown_keyword": "unknown keyword argument 'c'",
    "duplicate_keyword": "duplicate keyword argument 'b'",
    "keyword_positional_overlap": "keyword argument 'a' overlaps a positional argument",
    "java_method_omit_arg": "unknown method signature java/lang/String.substring",
    "lambda_unannotated_default": "default arguments on lambdas are not supported",
    "function_value_keyword_call": "keyword arguments are unsupported",
}


_IMPLICIT_BASE = (
    "class Base:\n"
    "    x: int\n"
    "    tag: str\n\n"
    '    def __init__(self, x: int = 3, tag: str = "b") -> None:\n'
    "        self.x = x\n"
    "        self.tag = tag\n"
)

_IMPLICIT_CHILDREN: dict[str, str] = {
    "no_constructor": (
        "from Base import Base\n\n"
        "class Child(Base):\n"
        "    def get(self) -> int:\n"
        "        return 1\n"
    ),
    "own_constructor": (
        "from Base import Base\n\n"
        "class Child(Base):\n"
        "    y: int\n\n"
        "    def __init__(self, y: int) -> None:\n"
        "        self.y = y\n"
    ),
}

_CROSS_FILE_REJECTIONS: dict[str, tuple[str, str, str]] = {
    "bad_literal": (
        "def f(x: int = 'bad') -> int:\n    return x\n",
        "from Base import f\ndef run() -> int:\n    return f(1)\n",
        "Base.py:1: default for parameter 'x': "
        "default literal does not match parameter type I",
    ),
    "self_default": (
        "class B:\n    def m(self = 1) -> int:\n        return 1\n",
        "from Base import B\ndef run(b: B) -> int:\n    return b.m()\n",
        "Base.py:2: default value on 'self' is unsupported",
    ),
    "dataclass_field": (
        "from dataclasses import dataclass\n\n"
        "@dataclass\nclass D:\n    n: int = 'bad'\n",
        "from Base import D\ndef run() -> D:\n    return D()\n",
        "Base.py:5: dataclass default for 'n' must be a matching literal",
    ),
}

# Source, descriptor, and the constant value the dataclass rule keeps
# (``None``: rejected). The results match the rule before it was shared.
_DATACLASS_DEFAULTS: dict[str, tuple[str, str, object]] = {
    "int": ("7", "I", 7),
    "negative_int": ("-7", "I", -7),
    "int_as_float": ("2", "F", 2.0),
    "negative_float": ("-1.5", "F", -1.5),
    "bool": ("True", "Z", True),
    "str": ("'a'", "Ljava/lang/String;", "a"),
    "bool_as_int": ("True", "I", None),
    "negative_bool_as_int": ("-True", "I", None),
    "negative_bool": ("-True", "Z", None),
    "int_as_bool": ("1", "Z", None),
    "negative_str": ("-'a'", "Ljava/lang/String;", None),
    "none_str": ("None", "Ljava/lang/String;", None),
    "bytes": ("b'x'", "I", None),
    "float_as_int": ("1.5", "I", None),
    "name": ("x", "I", None),
    "negative_name": ("-x", "I", None),
    "long_descriptor": ("1", "J", 1),
    "float_as_long": ("1.5", "J", None),
}


class FunctionDefaultsCompileTests(unittest.TestCase):
    def _assert_cases(
        self, cases: dict[str, tuple[str, tuple[str, ...]]], *, promise: bool
    ) -> None:
        for label, (source, needles) in cases.items():
            with self.subTest(case=label):
                outputs = _compiled_with_stdlib_outputs(source, promise=promise)
                combined = "\n".join(outputs.values())
                for needle in needles:
                    self.assertIn(needle, combined)

    def test_positive_cases(self) -> None:
        self._assert_cases(_POSITIVE_CASES, promise=False)

    def test_wrapper_regressions(self) -> None:
        self._assert_cases(_WRAPPER_CASES, promise=True)


class FunctionDefaultsBaseAndIndexTests(unittest.TestCase):
    def test_implicit_base_call_passes_constructor_defaults(self) -> None:
        for label, child in _IMPLICIT_CHILDREN.items():
            with self.subTest(case=label):
                outputs = _compile_multi({"Base.py": _IMPLICIT_BASE, "Child.py": child})
                text = outputs["Child.j"]
                self.assertIn(
                    "    aload_0\n    iconst_3\n    ldc \"b\"\n"
                    "    invokespecial Base/<init>(ILjava/lang/String;)V",
                    text,
                )
                self.assertNotIn("invokespecial Base/<init>()V", text)

    def test_implicit_base_call_rejects_required_parameter(self) -> None:
        base = (
            "class Base:\n"
            "    x: int\n\n"
            "    def __init__(self, x: int, y: int = 2) -> None:\n"
            "        self.x = x + y\n"
        )
        with self.assertRaises(JasminCompilerError) as raised:
            _ = _compile_multi({"Base.py": base, "Child.py": _IMPLICIT_CHILDREN["no_constructor"]})
        self.assertIn(
            "Child.py:3: base class Base requires constructor argument 'x'",
            str(raised.exception),
        )

    def test_cross_file_invalid_defaults_rejected_by_indexer(self) -> None:
        # A compile of Host.py alone still indexes Base.py, so the index
        # itself must reject the bad default with its location.
        for label, (base, host, expected) in _CROSS_FILE_REJECTIONS.items():
            with self.subTest(case=label), tempfile.TemporaryDirectory() as temporary:
                src = Path(temporary)
                _ = (src / "Base.py").write_text(base, encoding="utf-8")
                _ = (src / "Host.py").write_text(host, encoding="utf-8")
                with self.assertRaises(JasminCompilerError) as raised:
                    _ = index_project_types(src)
                self.assertIn(expected, str(raised.exception))

    def test_dataclass_defaults_use_the_shared_literal_rule(self) -> None:
        for label, (text, descriptor, expected) in _DATACLASS_DEFAULTS.items():
            with self.subTest(case=label):
                found = _dataclass_default_constant(
                    ast.parse(text, mode="eval").body, descriptor
                )
                value = None if found is None else found.value
                self.assertEqual(value, expected)
                self.assertIs(type(value), type(expected))


class FunctionDefaultsCallTests(unittest.TestCase):
    def test_user_constructor_defaults_and_cross_file_imports(self) -> None:
        outputs = _compile_multi(
            {
                "Lib.py": (
                    'def join_val(a: int, b: int = 10, tag: str = "x") -> str:\n'
                    '    return f"{a}:{b}:{tag}"\n'
                ),
                "Box.py": (
                    "class Box:\n"
                    "    x: int\n"
                    "    y: int\n"
                    "    label: str\n\n"
                    '    def __init__(self, x: int, y: int = 4, label: str = "box") -> None:\n'
                    "        self.x = x\n"
                    "        self.y = y\n"
                    "        self.label = label\n\n"
                    '    def format(self, sep: str = "-", scale: int = 1) -> str:\n'
                    '        return f"{self.label}{sep}{self.x * scale}{sep}{self.y}"\n'
                ),
                "Caller.py": (
                    "from Box import Box\n"
                    "from Lib import join_val\n\n"
                    "def run() -> str:\n"
                    "    a = join_val(1)\n"
                    '    b = join_val(2, tag="z")\n'
                    "    box1 = Box(3)\n"
                    '    box2 = Box(5, label="hi")\n'
                    '    return f"{a}|{b}|{box1.format()}|{box2.format(scale=2)}"\n'
                ),
            }
        )
        caller = outputs["Caller.j"]
        self.assertIn("invokestatic Lib/join_val(IILjava/lang/String;)Ljava/lang/String;", caller)
        self.assertIn("invokespecial Box/<init>(IILjava/lang/String;)V", caller)
        self.assertIn("invokevirtual Box/format(Ljava/lang/String;I)Ljava/lang/String;", caller)
        self.assertIn('ldc "box"', caller)
        self.assertIn('ldc "-"', caller)

    def test_rejections(self) -> None:
        self.assertEqual(set(_REJECTION_MESSAGES), set(_REJECTION_CASES))
        cases = {
            label: (source, _REJECTION_MESSAGES[label])
            for label, source in _REJECTION_CASES.items()
        }
        _assert_rejected_compile_cases(self, cases, promise=False)

    def test_constructor_missing_required_and_extra_rejected(self) -> None:
        cases = {
            "missing_required": (
                "Box.py",
                "class Box:\n"
                "    x: int\n"
                "    def __init__(self, x: int, y: int = 2) -> None:\n"
                "        self.x = x + y\n",
                "from Box import Box\n"
                "def run() -> Box:\n"
                "    return Box()\n",
            ),
            "extra_arg": (
                "Box.py",
                "class Box:\n"
                "    x: int\n"
                "    def __init__(self, x: int, y: int = 2) -> None:\n"
                "        self.x = x + y\n",
                "from Box import Box\n"
                "def run() -> Box:\n"
                "    return Box(1, 2, 3)\n",
            ),
            "unknown_kwarg": (
                "Box.py",
                "class Box:\n"
                "    x: int\n"
                "    def __init__(self, x: int, y: int = 2) -> None:\n"
                "        self.x = x + y\n",
                "from Box import Box\n"
                "def run() -> Box:\n"
                "    return Box(1, z=3)\n",
            ),
        }
        for label, (box_file, box_src, caller_src) in cases.items():
            with self.subTest(case=label), self.assertRaises(JasminCompilerError):
                _ = _compile_multi({box_file: box_src, "Caller.py": caller_src})


_ROUND_TRIP_FILES: dict[str, str] = {
    "Helper.py": (
        'def calc(a: int, b: int = -4, c: str = "def", flag: bool = False) -> str:\n'
        '    label = "true" if flag else "false"\n'
        '    return f"{a},{b},{c},{label}"\n'
    ),
    "Box.py": (
        "class Box:\n"
        "    x: int\n"
        "    y: int\n"
        "    ratio: float\n"
        "    tag: str\n\n"
        '    def __init__(self, x: int, y: int = 5, ratio: float = -1.5, tag: str = "init") -> None:\n'
        "        self.x = x\n"
        "        self.y = y\n"
        "        self.ratio = ratio\n"
        "        self.tag = tag\n\n"
        '    def describe(self, prefix: str = "B", scale: int = 2) -> str:\n'
        "        tenths = int(self.ratio * 10.0)\n"
        '        return f"{prefix}:{self.x * scale}:{self.y}:{tenths}:{self.tag}"\n'
    ),
    "Shape.py": (
        "class Shape:\n"
        "    side: int\n\n"
        "    def __init__(self, side: int = 9) -> None:\n"
        "        self.side = side\n"
        "        print(side * side)\n"
    ),
    "Square.py": (
        "from Shape import Shape\n\n"
        "class Square(Shape):\n"
        "    def name(self) -> str:\n"
        '        return "square"\n'
    ),
    "Main.py": (
        "from Box import Box\n"
        "from Helper import calc\n"
        "from Square import Square\n\n"
        "def local_fn(a: int, b: int = 10, c: int = 20) -> int:\n"
        "    return a * 100 + b * 10 + c\n\n"
        "def main(args: list[str]) -> None:\n"
        "    print(local_fn(1))\n"
        "    print(local_fn(1, 2))\n"
        "    print(local_fn(1, c=3))\n"
        "    print(calc(7))\n"
        '    print(calc(7, flag=True))\n'
        '    print(calc(7, c="hi"))\n'
        "    b1 = Box(3)\n"
        '    b2 = Box(4, tag="custom")\n'
        "    print(b1.describe())\n"
        "    print(b2.describe(scale=3))\n"
        "    square = Square()\n"
        "    print(square.name())\n"
    ),
}

_ROUND_TRIP_OUTPUT = [
    "220",
    "140",
    "203",
    "7,-4,def,false",
    "7,-4,def,true",
    "7,-4,hi,false",
    "B:6:5:-15:init",
    "B:12:5:-15:custom",
    "81",
    "square",
]


class FunctionDefaultsJvmRoundTripTests(unittest.TestCase):
    def test_jvm_round_trip_defaults(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, _javac_bin, java_bin = tools
        classes_out = self._run_project(_ROUND_TRIP_FILES, jasmin_jar, java_bin)
        self.assertEqual(classes_out, _ROUND_TRIP_OUTPUT)

    def _run_project(
        self, files: dict[str, str], jasmin_jar: Path, java_bin: str
    ) -> list[str]:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            src = root / "src"
            classes = root / "classes"
            src.mkdir()
            classes.mkdir()
            for rel, content in files.items():
                _ = (src / rel).write_text(content, encoding="utf-8")
            _ = (root / "AndroidManifest.xml").write_text("<manifest />", encoding="utf-8")
            _alias_catalog(root / "jars.db")
            self.assertEqual(compile_project(root), 0)
            j_files = sorted((root / ".py2apk" / "j").rglob("*.j"))
            j_files.append(ensure_stdlib_jasmin() / "py2apk.j")
            for j_path in j_files:
                _ = subprocess.run(  # noqa: S603
                    [java_bin, "-jar", str(jasmin_jar), "-d", str(classes), str(j_path)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            return _run_verified_class(java_bin, classes, "Main").stdout.splitlines()

    def test_cross_module_call_forms_both_orders(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, _javac_bin, java_bin = tools
        callee = (
            "LIMIT = 10\n"
            "def total(*nums: int, scale: int = LIMIT) -> int:\n"
            "    acc = 0\n"
            "    for n in nums:\n"
            "        acc += n\n"
            "    return acc * scale\n"
        )
        main = (
            "from Callee import total\n"
            "def main(args: list[str]) -> None:\n"
            "    print(total(1, 2, 3))\n"
            "    print(total(2, 3, scale=4))\n"
        )
        for files in (
            {"Callee.py": callee, "Main.py": main},
            {"Main.py": main, "Callee.py": callee},
        ):
            out = self._run_project(files, jasmin_jar, java_bin)
            self.assertEqual(out, ["60", "20"])


if __name__ == "__main__":
    unittest.main()
