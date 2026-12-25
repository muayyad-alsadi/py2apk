"""Tests for super().__init__(...) constructor chaining on Java and project bases."""

from __future__ import annotations

import ast
import io
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path

from _compile_helpers import (
    _alias_catalog,
    _run_verified_class,
)

from Py2APK.cli_compile import compile_project
from Py2APK.compiler_j import (
    JasminCompilerError,
    compile_py2j,
    index_project_types,
)
from Py2APK.compiler_j.types import Target
from Py2APK.jar_index import JarCatalog
from Py2APK.stdlib_cache import _runtime_catalog

_STUBS = Path(__file__).resolve().parent.parent / "ty-stubs"
_PLACEMENT = "super().__init__() is only allowed as the first statement of __init__"
_SUPER_ARGUMENTS = "super() with arguments is unsupported"
_CATALOG_HOST = (
    "from collections.abc import AsyncIterator, Iterator\n"
    "from contextlib import contextmanager\n"
    "from com.example import MsgOnly\n"
    "from java.io import IOException\n"
    "from java.lang import Runnable\n"
)
_INIT = "    def __init__(self, msg: str) -> None:\n"
_DEFAULTED_BASE = (
    "class Base:\n"
    "    x: int\n"
    "    label: str\n"
    "    def __init__(self, x: int, y: int = 4, label: str = \"b\") -> None:\n"
    "        self.x = x + y\n"
    "        self.label = label\n"
)

# Each case: the source after _CATALOG_HOST, the text of the bad line, the error.
_PLACEMENT_CASES: dict[str, tuple[str, str, str]] = {
    "nested_function": (
        "class Host(MsgOnly):\n" + _INIT + "        def inner() -> None:\n"
        "            super().__init__(msg)\n",
        "            super().__init__(msg)",
        _PLACEMENT,
    ),
    "nested_function_after_super_init": (
        "class Host(MsgOnly):\n" + _INIT + "        super().__init__(msg)\n"
        "        def inner() -> None:\n"
        "            super().__init__(msg)\n",
        "            super().__init__(msg)",
        _PLACEMENT,
    ),
    "nested_class_keeps_its_own_error": (
        "class Host(IOException):\n"
        "    def make(self) -> None:\n"
        "        class Inner(IOException):\n"
        "            def __init__(self) -> None:\n"
        "                super().__init__()\n",
        "        class Inner(IOException):",
        "[closures_nested] local classes inside functions are not supported",
    ),
    "constructor_lambda": (
        "class Host(MsgOnly):\n"
        + _INIT
        + "        r: Runnable = lambda: super().__init__(msg)\n",
        "        r: Runnable = lambda: super().__init__(msg)",
        _PLACEMENT,
    ),
    "own_argument": (
        "class Host(MsgOnly):\n"
        + _INIT
        + "        super().__init__(super().__init__(msg))\n",
        "        super().__init__(super().__init__(msg))",
        _PLACEMENT,
    ),
    "module_function": (
        "def reset() -> None:\n    super().__init__()\n",
        "    super().__init__()",
        _PLACEMENT,
    ),
    "generator_body": (
        "class Host(IOException):\n"
        "    def items(self) -> Iterator[int]:\n"
        "        super().__init__('x')\n"
        "        yield 1\n",
        "        super().__init__('x')",
        _PLACEMENT,
    ),
    "context_manager_body": (
        "class Host(IOException):\n"
        "    @contextmanager\n"
        "    def scope(self) -> Iterator[int]:\n"
        "        super().__init__('x')\n"
        "        yield 1\n",
        "        super().__init__('x')",
        _PLACEMENT,
    ),
    "async_body": (
        "class Host(IOException):\n"
        "    async def load(self) -> int:\n"
        "        super().__init__('x')\n"
        "        return 1\n",
        "        super().__init__('x')",
        _PLACEMENT,
    ),
    "async_generator_body": (
        "class Host(IOException):\n"
        "    async def items(self) -> AsyncIterator[int]:\n"
        "        super().__init__('x')\n"
        "        yield 1\n",
        "        super().__init__('x')",
        _PLACEMENT,
    ),
    "self_field_in_argument": (
        "class Host(IOException):\n"
        "    text: str\n" + _INIT + "        super().__init__(self.text)\n",
        "        super().__init__(self.text)",
        "super().__init__() arguments cannot use self",
    ),
    "self_method_in_argument": (
        "class Host(IOException):\n"
        "    def text(self) -> str:\n"
        "        return 'x'\n" + _INIT + "        super().__init__(self.text())\n",
        "        super().__init__(self.text())",
        "super().__init__() arguments cannot use self",
    ),
    "statement_between_docstring_and_call": (
        "class Host(IOException):\n" + _INIT + '        """Doc."""\n'
        "        print(msg)\n"
        "        super().__init__(msg)\n",
        "        super().__init__(msg)",
        _PLACEMENT,
    ),
    "super_with_arguments": (
        "class Host(IOException):\n" + _INIT + "        super(Host, self).__init__(msg)\n",
        "        super(Host, self).__init__(msg)",
        _SUPER_ARGUMENTS,
    ),
    "super_with_arguments_without_no_arg_base": (
        "class Host(MsgOnly):\n" + _INIT + "        super(Host, self).__init__(msg)\n",
        "        super(Host, self).__init__(msg)",
        _SUPER_ARGUMENTS,
    ),
}


def _stub_constructors(stub: str, class_name: str) -> tuple[list[str], list[str]]:
    """Return the bases and the ``__init__`` overloads of a stub class."""
    tree = ast.parse((_STUBS / stub).read_text(encoding="utf-8"))
    found = next(
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == class_name
    )
    constructors = [
        ast.unparse(item.args)
        for item in found.body
        if isinstance(item, ast.FunctionDef)
        and item.name == "__init__"
        and [ast.unparse(name) for name in item.decorator_list] == ["overload"]
    ]
    return [ast.unparse(base) for base in found.bases], constructors


def _seed_super_catalog(
    database: Path,
    *,
    extra_classes: tuple[tuple[str, str | None, int], ...] = (),
    extra_methods: tuple[tuple[str, str, str, str, int, str, str], ...] = (),
    api_levels: tuple[tuple[str, str, int], ...] = (),
) -> None:
    _alias_catalog(database)
    with closing(sqlite3.connect(database)) as connection:
        _ = connection.executemany(
            "INSERT OR IGNORE INTO classes (internal, super_internal, is_interface) "
            "VALUES (?, ?, ?)",
            (
                ("java/lang/Object", None, 0),
                ("java/lang/Throwable", "java/lang/Object", 0),
                ("java/lang/Exception", "java/lang/Throwable", 0),
                ("java/io/IOException", "java/lang/Exception", 0),
                ("java/lang/Runnable", "java/lang/Object", 1),
                ("com/example/MsgOnly", "java/lang/Exception", 0),
                ("com/example/NoInitChild", "java/lang/Exception", 0),
                ("com/example/EmptyCatalogBase", "java/lang/Object", 0),
                ("com/example/NamedBase", "java/lang/Object", 0),
                ("com/example/GatedBase", "java/lang/Object", 0),
                *extra_classes,
            ),
        )
        _ = connection.executemany(
            "INSERT OR IGNORE INTO methods "
            "(owner, name, params, result, is_static, opcode, param_names) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                ("java/lang/Object", "<init>", "", "V", 0, "invokespecial", ""),
                ("java/lang/Throwable", "<init>", "", "V", 0, "invokespecial", ""),
                (
                    "java/lang/Throwable",
                    "<init>",
                    "Ljava/lang/String;",
                    "V",
                    0,
                    "invokespecial",
                    "",
                ),
                (
                    "java/lang/Throwable",
                    "getMessage",
                    "",
                    "Ljava/lang/String;",
                    0,
                    "invokevirtual",
                    "",
                ),
                ("java/lang/Exception", "<init>", "", "V", 0, "invokespecial", ""),
                (
                    "java/lang/Exception",
                    "<init>",
                    "Ljava/lang/String;",
                    "V",
                    0,
                    "invokespecial",
                    "",
                ),
                ("java/io/IOException", "<init>", "", "V", 0, "invokespecial", ""),
                (
                    "java/io/IOException",
                    "<init>",
                    "Ljava/lang/String;",
                    "V",
                    0,
                    "invokespecial",
                    "",
                ),
                (
                    "com/example/MsgOnly",
                    "<init>",
                    "Ljava/lang/String;",
                    "V",
                    0,
                    "invokespecial",
                    "",
                ),
                (
                    "com/example/MsgOnly",
                    "ping",
                    "",
                    "I",
                    0,
                    "invokevirtual",
                    "",
                ),
                ("com/example/NoInitChild", "<init>", "", "V", 0, "invokespecial", ""),
                (
                    "com/example/NamedBase",
                    "<init>",
                    "Ljava/lang/String;I",
                    "V",
                    0,
                    "invokespecial",
                    "label,count",
                ),
                (
                    "com/example/GatedBase",
                    "<init>",
                    "Ljava/lang/String;",
                    "V",
                    0,
                    "invokespecial",
                    "",
                ),
                *extra_methods,
            ),
        )
        if api_levels:
            _ = connection.execute(
                "CREATE TABLE IF NOT EXISTS api_levels "
                "(owner TEXT NOT NULL, member TEXT NOT NULL, since INTEGER NOT NULL)"
            )
            _ = connection.executemany(
                "INSERT OR REPLACE INTO api_levels (owner, member, since) "
                "VALUES (?, ?, ?)",
                api_levels,
            )
        connection.commit()


def _compile_files(
    files: dict[str, str],
    target: str = "Host.py",
    *,
    min_api: int | None = None,
    api_levels: tuple[tuple[str, str, int], ...] = (),
) -> dict[str, str]:
    with tempfile.TemporaryDirectory() as temporary_directory:
        root = Path(temporary_directory)
        database = root / "jars.db"
        _seed_super_catalog(database, api_levels=api_levels)
        source_root = root / "src"
        source_root.mkdir()
        for rel_path, text in files.items():
            path = source_root / rel_path
            path.parent.mkdir(parents=True, exist_ok=True)
            _ = path.write_text(text, encoding="utf-8")
        project = index_project_types(source_root)
        catalog = JarCatalog(database)
        try:
            source = source_root / target
            output = root / f"{source.stem}.j"
            written = compile_py2j(
                source, output, catalog, project, Target(min_api)
            )
        finally:
            catalog.close()
        return {path.name: path.read_text(encoding="utf-8") for path in written}


class SuperInitCompileTests(unittest.TestCase):
    def test_compile_cases(self) -> None:
        cases: dict[str, tuple[dict[str, str], str, list[str], list[str]]] = {
            "java_msg_only_no_duplicate": (
                {
                    "Host.py": (
                        "from com.example import MsgOnly\n"
                        "class Host(MsgOnly):\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        super().__init__(msg)\n"
                    )
                },
                "Host.j",
                ["invokespecial com/example/MsgOnly/<init>(Ljava/lang/String;)V"],
                ["invokespecial com/example/MsgOnly/<init>()V"],
            ),
            "docstring_before_super_init": (
                {
                    "Host.py": (
                        "from com.example import MsgOnly\n"
                        "class Host(MsgOnly):\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        '        """Doc."""\n'
                        "        super().__init__(msg)\n"
                    )
                },
                "Host.j",
                ["invokespecial com/example/MsgOnly/<init>(Ljava/lang/String;)V"],
                ["invokespecial com/example/MsgOnly/<init>()V"],
            ),
            "java_explicit_no_arg": (
                {
                    "Host.py": (
                        "from java.io import IOException\n"
                        "class Host(IOException):\n"
                        "    def __init__(self) -> None:\n"
                        "        super().__init__()\n"
                    )
                },
                "Host.j",
                ["invokespecial java/io/IOException/<init>()V"],
                [],
            ),
            "super_other_method_unchanged": (
                {
                    "Host.py": (
                        "from com.example import MsgOnly\n"
                        "class Host(MsgOnly):\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        super().__init__(msg)\n"
                        "    def check(self) -> int:\n"
                        "        return super().ping()\n"
                    )
                },
                "Host.j",
                [
                    "invokespecial com/example/MsgOnly/<init>(Ljava/lang/String;)V",
                    "invokespecial com/example/MsgOnly/ping()I",
                ],
                ["invokespecial com/example/MsgOnly/<init>()V"],
            ),
            "no_base_calls_object_init": (
                {
                    "Host.py": (
                        "class Host:\n"
                        "    def __init__(self) -> None:\n"
                        "        super().__init__()\n"
                    )
                },
                "Host.j",
                ["invokespecial java/lang/Object/<init>()V"],
                [],
            ),
            "interface_base_calls_object_init": (
                {
                    "Host.py": (
                        "from java.lang import Runnable\n"
                        "class Host(Runnable):\n"
                        "    def __init__(self) -> None:\n"
                        "        super().__init__()\n"
                        "    def run(self) -> None:\n"
                        "        pass\n"
                    )
                },
                "Host.j",
                [
                    ".implements java/lang/Runnable",
                    "invokespecial java/lang/Object/<init>()V",
                ],
                [],
            ),
            "java_named_keywords": (
                {
                    "Host.py": (
                        "from com.example import NamedBase\n"
                        "class Host(NamedBase):\n"
                        "    def __init__(self, n: int, name: str) -> None:\n"
                        "        super().__init__(count=n, label=name)\n"
                    )
                },
                "Host.j",
                [
                    "invokespecial com/example/NamedBase/<init>(Ljava/lang/String;I)V"
                ],
                ["invokespecial com/example/NamedBase/<init>()V"],
            ),
            "project_base_cross_file_positional_and_keyword": (
                {
                    "Base.py": (
                        "class Base:\n"
                        "    label: str\n"
                        "    count: int\n"
                        "    def __init__(self, label: str, count: int) -> None:\n"
                        "        self.label = label\n"
                        "        self.count = count\n"
                    ),
                    "Host.py": (
                        "from Base import Base\n"
                        "class Host(Base):\n"
                        "    def __init__(self, n: int, text: str) -> None:\n"
                        "        super().__init__(count=n, label=text)\n"
                    ),
                },
                "Host.j",
                ["invokespecial Base/<init>(Ljava/lang/String;I)V"],
                ["invokespecial Base/<init>()V"],
            ),
            "dataclass_base_keyword_and_default": (
                {
                    "Item.py": (
                        "from dataclasses import dataclass\n"
                        "@dataclass\n"
                        "class Item:\n"
                        "    name: str\n"
                        "    retries: int = 3\n"
                    ),
                    "Host.py": (
                        "from Item import Item\n"
                        "class Host(Item):\n"
                        "    def __init__(self, label: str) -> None:\n"
                        "        super().__init__(name=label)\n"
                    ),
                },
                "Host.j",
                [
                    "iconst_3",
                    "invokespecial Item/<init>(Ljava/lang/String;I)V",
                ],
                ["invokespecial Item/<init>()V"],
            ),
            "project_base_omitted_default": (
                {
                    "Base.py": _DEFAULTED_BASE,
                    "Host.py": (
                        "from Base import Base\n"
                        "class Host(Base):\n"
                        "    def __init__(self, n: int) -> None:\n"
                        "        super().__init__(n)\n"
                    ),
                },
                "Host.j",
                [
                    "    aload_0\n    iload 1\n    iconst_4\n    ldc \"b\"\n"
                    "    invokespecial Base/<init>(IILjava/lang/String;)V"
                ],
                [],
            ),
            "project_base_keyword_fills_earlier_default": (
                {
                    "Base.py": _DEFAULTED_BASE,
                    "Host.py": (
                        "from Base import Base\n"
                        "class Host(Base):\n"
                        "    def __init__(self, tag: str) -> None:\n"
                        "        super().__init__(9, label=tag)\n"
                    ),
                },
                "Host.j",
                [
                    "    bipush 9\n    iconst_4\n    aload 1\n"
                    "    invokespecial Base/<init>(IILjava/lang/String;)V"
                ],
                [],
            ),
            "legacy_empty_catalog_implicit_default": (
                {
                    "Host.py": (
                        "from com.example import EmptyCatalogBase\n"
                        "class Host(EmptyCatalogBase):\n"
                        "    pass\n"
                    )
                },
                "Host.j",
                ["invokespecial com/example/EmptyCatalogBase/<init>()V"],
                [],
            ),
        }
        for label, (files, out_name, expected, forbidden) in cases.items():
            with self.subTest(case=label):
                outputs = _compile_files(files)
                text = outputs[out_name]
                for snippet in expected:
                    self.assertIn(snippet, text)
                for snippet in forbidden:
                    self.assertNotIn(snippet, text)
                self.assertEqual(text.count("/<init>("), 1)

    def test_multi_level_project_chain_has_one_super_call_per_constructor(
        self,
    ) -> None:
        files = {
            "Grand.py": (
                "class Grand:\n"
                "    code: int\n"
                "    def __init__(self, code: int) -> None:\n"
                "        self.code = code\n"
            ),
            "Parent.py": (
                "from Grand import Grand\n"
                "class Parent(Grand):\n"
                "    name: str\n"
                "    def __init__(self, name: str, code: int) -> None:\n"
                "        super().__init__(code)\n"
                "        self.name = name\n"
            ),
            "Child.py": (
                "from Parent import Parent\n"
                "class Child(Parent):\n"
                "    def __init__(self, name: str) -> None:\n"
                "        super().__init__(name, 7)\n"
            ),
        }
        for target, out_name, expected_call in (
            ("Grand.py", "Grand.j", "invokespecial java/lang/Object/<init>()V"),
            ("Parent.py", "Parent.j", "invokespecial Grand/<init>(I)V"),
            (
                "Child.py",
                "Child.j",
                "invokespecial Parent/<init>(Ljava/lang/String;I)V",
            ),
        ):
            with self.subTest(target=target):
                text = _compile_files(files, target=target)[out_name]
                self.assertIn(expected_call, text)
                self.assertEqual(text.count("/<init>("), 1)

    def test_java_base_constructor_api_level_check(self) -> None:
        files = {
            "Host.py": (
                "from com.example import GatedBase\n"
                "class Host(GatedBase):\n"
                "    def __init__(self, msg: str) -> None:\n"
                "        super().__init__(msg)\n"
            )
        }
        levels = (("com/example/GatedBase", "<init>(Ljava/lang/String;)V", 30),)
        ok = _compile_files(files, min_api=30, api_levels=levels)["Host.j"]
        self.assertIn(
            "invokespecial com/example/GatedBase/<init>(Ljava/lang/String;)V", ok
        )
        with self.assertRaises(JasminCompilerError) as raised:
            _ = _compile_files(files, min_api=24, api_levels=levels)
        self.assertIn("requires API 30", str(raised.exception))

    def test_direct_base_only_rejects_ancestor_constructor(self) -> None:
        java_case = {
            "Host.py": (
                "from com.example import NoInitChild\n"
                "class Host(NoInitChild):\n"
                "    def __init__(self, msg: str) -> None:\n"
                "        super().__init__(msg)\n"
            )
        }
        with self.assertRaises(JasminCompilerError) as raised:
            _ = _compile_files(java_case)
        self.assertIn("unknown super constructor", str(raised.exception))

        project_case = {
            "Grand.py": (
                "class Grand:\n"
                "    def __init__(self, msg: str) -> None:\n"
                "        pass\n"
            ),
            "Parent.py": (
                "from Grand import Grand\n"
                "class Parent(Grand):\n"
                "    def __init__(self) -> None:\n"
                "        super().__init__('ok')\n"
            ),
            "Host.py": (
                "from Parent import Parent\n"
                "class Host(Parent):\n"
                "    def __init__(self, msg: str) -> None:\n"
                "        super().__init__(msg)\n"
            ),
        }
        with self.assertRaises(JasminCompilerError) as raised:
            _ = _compile_files(project_case)
        self.assertIn("expected 0 arguments, got 1", str(raised.exception))

    def test_rejection_cases(self) -> None:
        cases: dict[str, tuple[dict[str, str], str]] = {
            "not_first_statement": (
                {
                    "Host.py": (
                        "from com.example import MsgOnly\n"
                        "class Host(MsgOnly):\n"
                        "    x: int\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        self.x = 1\n"
                        "        super().__init__(msg)\n"
                    )
                },
                f"Host.py:6: {_PLACEMENT}",
            ),
            "not_first_statement_with_no_arg_base": (
                {
                    "Host.py": (
                        "from java.io import IOException\n"
                        "class Host(IOException):\n"
                        "    x: int\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        self.x = 1\n"
                        "        super().__init__(msg)\n"
                    )
                },
                "first statement of __init__",
            ),
            "duplicate_super_init": (
                {
                    "Host.py": (
                        "from com.example import MsgOnly\n"
                        "class Host(MsgOnly):\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        super().__init__(msg)\n"
                        "        super().__init__(msg)\n"
                    )
                },
                "first statement of __init__",
            ),
            "in_non_constructor_method": (
                {
                    "Host.py": (
                        "from java.io import IOException\n"
                        "class Host(IOException):\n"
                        "    def reset(self, msg: str) -> None:\n"
                        "        super().__init__(msg)\n"
                    )
                },
                "first statement of __init__",
            ),
            "in_lambda": (
                {
                    "Host.py": (
                        "from java.io import IOException\n"
                        "from java.lang import Runnable\n"
                        "class Host(IOException):\n"
                        "    def make(self) -> Runnable:\n"
                        "        r: Runnable = lambda: super().__init__('x')\n"
                        "        return r\n"
                    )
                },
                "first statement of __init__",
            ),
            "in_assignment": (
                {
                    "Host.py": (
                        "from java.io import IOException\n"
                        "class Host(IOException):\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        x = super().__init__(msg)\n"
                    )
                },
                "first statement of __init__",
            ),
            "in_return": (
                {
                    "Host.py": (
                        "from java.io import IOException\n"
                        "class Host(IOException):\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        return super().__init__(msg)\n"
                    )
                },
                "first statement of __init__",
            ),
            "wrong_arg_type_java": (
                {
                    "Host.py": (
                        "from com.example import MsgOnly\n"
                        "class Host(MsgOnly):\n"
                        "    def __init__(self, n: int) -> None:\n"
                        "        super().__init__(n)\n"
                    )
                },
                "unknown super constructor",
            ),
            "wrong_arg_type_project": (
                {
                    "Base.py": (
                        "class Base:\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        pass\n"
                    ),
                    "Host.py": (
                        "from Base import Base\n"
                        "class Host(Base):\n"
                        "    def __init__(self, n: int) -> None:\n"
                        "        super().__init__(n)\n"
                    ),
                },
                "argument has type I, expected Ljava/lang/String;",
            ),
            "unknown_base_constructor_empty_catalog": (
                {
                    "Host.py": (
                        "from com.example import EmptyCatalogBase\n"
                        "class Host(EmptyCatalogBase):\n"
                        "    def __init__(self) -> None:\n"
                        "        super().__init__()\n"
                    )
                },
                "unknown super constructor",
            ),
            "keyword_without_parameter_names": (
                {
                    "Host.py": (
                        "from com.example import MsgOnly\n"
                        "class Host(MsgOnly):\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        super().__init__(message=msg)\n"
                    )
                },
                "keyword arguments need parameter names",
            ),
            "explicit_super_no_matching_java_constructor": (
                {
                    "Host.py": (
                        "from com.example import MsgOnly\n"
                        "class Host(MsgOnly):\n"
                        "    def __init__(self) -> None:\n"
                        "        super().__init__()\n"
                    )
                },
                "unknown super constructor",
            ),
            "missing_no_arg_java_default_constructor": (
                {
                    "Host.py": (
                        "from com.example import MsgOnly\n"
                        "class Host(MsgOnly):\n"
                        "    pass\n"
                    )
                },
                "has no no-arg constructor",
            ),
            "missing_no_arg_java_explicit_init": (
                {
                    "Host.py": (
                        "from com.example import MsgOnly\n"
                        "class Host(MsgOnly):\n"
                        "    def __init__(self) -> None:\n"
                        "        pass\n"
                    )
                },
                "has no no-arg constructor",
            ),
            "missing_required_project_argument": (
                {
                    "Base.py": _DEFAULTED_BASE,
                    "Host.py": (
                        "from Base import Base\n"
                        "class Host(Base):\n"
                        "    def __init__(self) -> None:\n"
                        "        super().__init__(label=\"z\")\n"
                    ),
                },
                "Host.py:4: missing argument for parameter 'x'",
            ),
            "missing_no_arg_project_default_constructor": (
                {
                    "Base.py": (
                        "class Base:\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        pass\n"
                    ),
                    "Host.py": (
                        "from Base import Base\n"
                        "class Host(Base):\n"
                        "    pass\n"
                    ),
                },
                "requires constructor argument 'msg'; call super().__init__(...)",
            ),
            "missing_no_arg_project_explicit_init": (
                {
                    "Base.py": (
                        "class Base:\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        pass\n"
                    ),
                    "Host.py": (
                        "from Base import Base\n"
                        "class Host(Base):\n"
                        "    def __init__(self) -> None:\n"
                        "        pass\n"
                    ),
                },
                "requires constructor argument 'msg'; call super().__init__(...)",
            ),
        }
        for label, (files, expected) in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(JasminCompilerError) as raised:
                    _ = _compile_files(files)
                self.assertIn(expected, str(raised.exception))

    def test_runtime_catalog_gaierror_and_superclass_row(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            database = root / "runtime.db"
            _runtime_catalog(database)
            source = root / "src" / "GaiErrorDemo.py"
            source.parent.mkdir(parents=True)
            _ = source.write_text(
                "from java.net import UnknownHostException\n"
                "class gaierror(UnknownHostException):\n"
                "    def __init__(self, message: str) -> None:\n"
                "        super().__init__(message)\n",
                encoding="utf-8",
            )
            output = root / "GaiErrorDemo.j"
            catalog = JarCatalog(database)
            try:
                self.assertEqual(
                    catalog.super_of("java/net/UnknownHostException"),
                    "java/io/IOException",
                )
                for owner in (
                    "java/lang/Throwable",
                    "java/lang/Exception",
                    "java/lang/RuntimeException",
                    "java/io/IOException",
                    "java/net/UnknownHostException",
                ):
                    params = {
                        row[0] for row in catalog.methods(owner, "<init>")
                    }
                    self.assertIn("", params, owner)
                    self.assertIn("Ljava/lang/String;", params, owner)
                _ = compile_py2j(source, output, catalog, {})
            finally:
                catalog.close()
            text = output.read_text(encoding="utf-8")
            self.assertIn(".super java/net/UnknownHostException", text)
            self.assertIn(
                "invokespecial java/net/UnknownHostException/<init>(Ljava/lang/String;)V",
                text,
            )
            self.assertNotIn(
                "invokespecial java/net/UnknownHostException/<init>()V",
                text,
            )


class SuperInitPlacementTests(unittest.TestCase):
    def test_rejected_positions(self) -> None:
        for label, (body, bad_line, expected) in _PLACEMENT_CASES.items():
            with self.subTest(case=label):
                source = _CATALOG_HOST + body
                line = source.splitlines().index(bad_line) + 1
                with self.assertRaises(JasminCompilerError) as raised:
                    _ = _compile_files({"Host.py": source})
                self.assertIn(f"Host.py:{line}: {expected}", str(raised.exception))

    def test_later_call_on_project_base(self) -> None:
        files = {
            "Base.py": "class Base:\n" + _INIT + "        pass\n",
            "Host.py": (
                "from Base import Base\n"
                "class Host(Base):\n"
                "    x: int\n" + _INIT + "        self.x = 1\n"
                "        super().__init__(msg)\n"
            ),
        }
        with self.assertRaises(JasminCompilerError) as raised:
            _ = _compile_files(files)
        self.assertIn(f"Host.py:6: {_PLACEMENT}", str(raised.exception))


class SuperInitImplicitAndStubTests(unittest.TestCase):
    def test_implicit_java_constructor_checks_api_level(self) -> None:
        for label, body in (
            ("generated", "    pass\n"),
            ("explicit", "    def __init__(self) -> None:\n        pass\n"),
        ):
            with self.subTest(case=label):
                with self.assertRaises(JasminCompilerError) as raised:
                    _ = _compile_files(
                        {"Host.py": f"{_CATALOG_HOST}class Host(IOException):\n{body}"},
                        min_api=21,
                        api_levels=(("java/io/IOException", "<init>()V", 30),),
                    )
                self.assertIn(
                    "requires API 30, minSdkVersion is 21", str(raised.exception)
                )

    def test_stub_constructors(self) -> None:
        for stub, name, base in (
            ("java/io.pyi", "IOException", "Exception"),
            ("java/net.pyi", "UnknownHostException", "IOException"),
        ):
            with self.subTest(stub=stub):
                bases, constructors = _stub_constructors(stub, name)
                self.assertEqual(bases, [base])
                self.assertEqual(constructors, ["self", "self, message: str"])


class SuperInitJvmRoundTripTests(unittest.TestCase):
    def test_jvm_exception_subclass_and_error_round_trip(self) -> None:
        from test_print_call_and_bytes_text import _find_jvm_tools

        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, javac_bin, java_bin = tools
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_root = root / "src"
            classes = root / "classes"
            source_root.mkdir()
            classes.mkdir()
            _ = (source_root / "CustomError.py").write_text(
                "from java.lang import Exception\n"
                "class CustomError(Exception):\n"
                "    def __init__(self, message: str) -> None:\n"
                "        super().__init__(message)\n",
                encoding="utf-8",
            )
            _ = (source_root / "Base.py").write_text(
                _DEFAULTED_BASE + "    def text(self) -> str:\n"
                "        return f\"{self.x}:{self.label}\"\n",
                encoding="utf-8",
            )
            _ = (source_root / "Host.py").write_text(
                "from Base import Base\n"
                "class Host(Base):\n"
                "    def __init__(self, n: int) -> None:\n"
                "        super().__init__(n)\n",
                encoding="utf-8",
            )
            _ = (source_root / "UseError.py").write_text(
                "from py2apk import Error\n"
                "def make_error() -> Error:\n"
                "    return Error()\n",
                encoding="utf-8",
            )
            _ = (root / "AndroidManifest.xml").write_text(
                "<manifest />", encoding="utf-8"
            )
            _seed_super_catalog(root / "jars.db")
            with redirect_stdout(io.StringIO()):
                status = compile_project(root)
            self.assertEqual(status, 0)
            for j_path in sorted((root / ".py2apk" / "j").rglob("*.j")):
                assembled = subprocess.run(  # noqa: S603
                    [
                        java_bin,
                        "-jar",
                        str(jasmin_jar),
                        "-d",
                        str(classes),
                        str(j_path),
                    ],
                    check=False,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(assembled.returncode, 0, assembled.stderr)
                self.assertEqual(assembled.stderr, "")
            driver = root / "Driver.java"
            _ = driver.write_text(
                "public class Driver {\n"
                "    public static void main(String[] args) {\n"
                "        try {\n"
                "            throw new CustomError(\"boom\");\n"
                "        } catch (Exception e) {\n"
                "            System.out.println(e.getClass().getName() + \":\" + e.getMessage());\n"
                "        }\n"
                "        try {\n"
                "            throw UseError.make_error();\n"
                "        } catch (Exception e) {\n"
                "            System.out.println(e.getClass().getName());\n"
                "        }\n"
                "        System.out.println(new Host(3).text());\n"
                "    }\n"
                "}\n",
                encoding="utf-8",
            )
            compiled = subprocess.run(  # noqa: S603
                [javac_bin, "-cp", str(classes), "-d", str(classes), str(driver)],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            result = _run_verified_class(java_bin, classes, "Driver", timeout=20)
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                result.stdout.splitlines(),
                ["CustomError:boom", "py2apk.Error", "7:b"],
            )


if __name__ == "__main__":
    unittest.main()
