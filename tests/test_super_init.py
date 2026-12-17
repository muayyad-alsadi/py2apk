"""Tests for super().__init__(...) constructor chaining on Java and project bases."""

from __future__ import annotations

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
from Py2APK.jar_index import JarCatalog
from Py2APK.stdlib_cache import _runtime_catalog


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
                source, output, catalog, project, min_api=min_api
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
                "has no no-arg constructor",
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
            "in_nested_function": (
                {
                    "Host.py": (
                        "from java.io import IOException\n"
                        "class Host(IOException):\n"
                        "    def __init__(self, msg: str) -> None:\n"
                        "        def inner() -> None:\n"
                        "            super().__init__(msg)\n"
                    )
                },
                "unsupported statement FunctionDef",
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
                "requires constructor arguments",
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
                "requires constructor arguments",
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
                ["CustomError:boom", "py2apk.Error"],
            )


if __name__ == "__main__":
    unittest.main()
