"""Keyword arguments on Java calls and project functions."""

from __future__ import annotations

import ast
import sqlite3
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

from _compile_helpers import (
    _alias_catalog,
    _collection_catalog,
    _compiled_class,
    _compiled_with_stdlib,
)

from Py2APK.compiler_j import JasminCompilerError, compile_py2j, index_project_types
from Py2APK.compiler_j.calls import _guard_builtin_keywords
from Py2APK.compiler_j.compiler import _Compiler
from Py2APK.compiler_j.types import Target
from Py2APK.jar_index import API_CLASS_MEMBER, API_SCHEMA, JarCatalog

_STRING = "Ljava/lang/String;"


def _seed_java_catalog(
    database: Path,
    methods: list[tuple[object, ...]],
    api_levels: list[tuple[str, str, int]] | None,
    fields: list[tuple[str, str, str, int]] | None,
) -> None:
    _alias_catalog(database)
    connection = sqlite3.connect(database)
    _ = connection.executemany(
        "INSERT INTO classes (internal, super_internal, is_interface) VALUES (?, ?, ?)",
        (
            ("demo/Builder", "java/lang/Object", 0),
            ("demo/Base", "java/lang/Object", 0),
            ("demo/Outer", "java/lang/Object", 0),
            ("demo/Outer$Inner", "java/lang/Object", 0),
            ("demo/Problem", "java/lang/Exception", 0),
            ("java/lang/String", "java/lang/Object", 0),
            ("java/lang/CharSequence", "java/lang/Object", 1),
            ("java/lang/Appendable", "java/lang/Object", 1),
        ),
    )
    _ = connection.executemany(
        "INSERT INTO class_interfaces (owner, interface) VALUES (?, ?)",
        (
            ("java/lang/String", "java/lang/CharSequence"),
            ("java/lang/String", "java/lang/Appendable"),
        ),
    )
    _ = connection.executemany(
        "INSERT INTO methods "
        "(owner, name, params, result, is_static, opcode, param_names) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        methods,
    )
    if fields:
        _ = connection.executemany(
            "INSERT INTO fields (owner, name, descriptor, is_static) VALUES (?, ?, ?, ?)",
            fields,
        )
    if api_levels is not None:
        _ = connection.executescript(API_SCHEMA)
        _ = connection.executemany(
            "INSERT INTO api_levels (owner, member, since) VALUES (?, ?, ?)",
            api_levels,
        )
    connection.commit()
    connection.close()


@dataclass(frozen=True)
class _CatalogExtras:
    """Optional catalog rows and the minimum API for one compile."""

    api_levels: list[tuple[str, str, int]] | None = None
    min_api: int | None = None
    fields: list[tuple[str, str, str, int]] | None = None


def _compile_java(
    source_text: str,
    methods: list[tuple[object, ...]],
    extra: dict[str, str] | None = None,
    extras: _CatalogExtras | None = None,
) -> str:
    options = extras or _CatalogExtras()
    with tempfile.TemporaryDirectory() as temporary_directory:
        root = Path(temporary_directory)
        database = root / "jars.db"
        _seed_java_catalog(database, methods, options.api_levels, options.fields)
        source = root / "src" / "Host.py"
        source.parent.mkdir(parents=True)
        _ = source.write_text(source_text)
        for name, text in (extra or {}).items():
            extra_path = root / "src" / name
            extra_path.parent.mkdir(parents=True, exist_ok=True)
            _ = extra_path.write_text(text)
        output = root / "Host.j"
        project = index_project_types(root / "src")
        catalog = JarCatalog(database)
        try:
            compile_py2j(source, output, catalog, project, Target(options.min_api))
        finally:
            catalog.close()
        return output.read_text()


def _builder_methods() -> list[tuple[object, ...]]:
    builder = "Ldemo/Builder;"
    return [
        ("demo/Builder", "<init>", _STRING, "V", 0, "invokespecial", "title"),
        ("demo/Builder", "setTitle", _STRING, builder, 0, "invokevirtual", "title"),
        ("demo/Builder", "setTitle", "I", builder, 0, "invokevirtual", "titleId"),
        (
            "demo/Builder",
            "show",
            _STRING + _STRING,
            "V",
            0,
            "invokevirtual",
            "title,message",
        ),
        (
            "demo/Builder",
            "format",
            _STRING + "I",
            _STRING,
            1,
            "invokestatic",
            "pattern,width",
        ),
        ("demo/Base", "greet", _STRING, "V", 0, "invokevirtual", "title"),
        ("demo/Builder", "length", _STRING, "I", 0, "invokevirtual", ""),
        (
            "demo/Builder",
            "copy",
            "Ljava/lang/CharSequence;",
            "V",
            0,
            "invokevirtual",
            "text",
        ),
        (
            "demo/Builder",
            "copy",
            "Ljava/lang/Appendable;",
            "V",
            0,
            "invokevirtual",
            "text",
        ),
    ]


class KeywordCallTests(unittest.TestCase):
    def test_reorders_java_keywords_and_picks_named_overloads(self) -> None:
        text = _compile_java(
            "\n".join(
                (
                    "from demo import Builder",
                    "",
                    "class Host:",
                    "    def run(self, builder: Builder) -> None:",
                    '        made = Builder(title="hi")',
                    '        builder.setTitle(title="hi")',
                    "        builder.setTitle(titleId=1)",
                    '        builder.show(message="m", title="t")',
                    '        label = Builder.format(width=4, pattern="n")',
                    "        builder.setTitle(label)",
                    "",
                )
            ),
            _builder_methods(),
        )

        self.assertIn("invokespecial demo/Builder/<init>(Ljava/lang/String;)V", text)
        self.assertIn(
            "invokevirtual demo/Builder/setTitle(Ljava/lang/String;)Ldemo/Builder;",
            text,
        )
        self.assertIn("invokevirtual demo/Builder/setTitle(I)Ldemo/Builder;", text)
        show = text.split("invokevirtual demo/Builder/show", 1)[0]
        self.assertLess(show.rindex('ldc "t"'), show.rindex('ldc "m"'))
        formatted = text.split("invokestatic demo/Builder/format", 1)[0]
        self.assertLess(formatted.rindex('ldc "n"'), formatted.rindex("iconst_4"))

    def test_reorders_project_functions_methods_and_super(self) -> None:
        text = _compile_java(
            "\n".join(
                (
                    "from Widget import Widget",
                    "from demo import Base",
                    "",
                    "class Host(Base):",
                    "    def __init__(self, title: str) -> None:",
                    "        pass",
                    "",
                    "    def paint(self, title: str, message: str) -> None:",
                    "        pass",
                    "",
                    "    def run(self) -> None:",
                    '        made = Widget(title="hi")',
                    '        other = Host(title="hi")',
                    '        self.paint(message="m", title="t")',
                    '        super().greet(title="hi")',
                    "",
                )
            ),
            _builder_methods(),
            {
                "Widget.py": "\n".join(
                    (
                        "class Widget:",
                        "    def __init__(self, title: str) -> None:",
                        "        pass",
                        "",
                    )
                )
            },
        )
        helper = _compile_java(
            "\n".join(
                (
                    "def helper(title: str, message: str) -> str:",
                    "    return title",
                    "",
                    "def run() -> str:",
                    '    return helper(message="m", title="t")',
                    "",
                )
            ),
            [],
        )

        self.assertIn("invokespecial Widget/<init>(Ljava/lang/String;)V", text)
        self.assertIn("invokespecial Host/<init>(Ljava/lang/String;)V", text)
        self.assertIn(
            "invokevirtual Host/paint(Ljava/lang/String;Ljava/lang/String;)V", text
        )
        paint = text.split("invokevirtual Host/paint", 1)[0]
        self.assertLess(paint.rindex('ldc "t"'), paint.rindex('ldc "m"'))
        self.assertIn("invokespecial demo/Base/greet(Ljava/lang/String;)V", text)
        self.assertIn(
            "invokestatic Host/helper(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;",
            helper,
        )
        called = helper.split("invokestatic Host/helper", 1)[0]
        self.assertLess(called.rindex('ldc "t"'), called.rindex('ldc "m"'))

    def test_rejects_bad_keywords(self) -> None:
        source = "\n".join(
            (
                "from demo import Builder",
                "",
                "class Host:",
                "    def run(self, builder: Builder, label: str) -> None:",
                "        {body}",
                "",
            )
        )
        cases = (
            ('builder.setTitle(**{"title": "hi"})', "unpacked keyword arguments"),
            (
                'builder.setTitle("hi", title="x")',
                "overlaps a positional argument",
            ),
            ('builder.setTitle(missing="x")', "unknown keyword argument 'missing'"),
            ('builder.show(title="t")', "missing argument for parameter 'message'"),
            ('builder.length(text="hi")', "need parameter names"),
            ('builder.copy(text=label)', "ambiguous keyword call"),
        )
        for body, message in cases:
            with self.subTest(body=body):
                with self.assertRaises(JasminCompilerError) as raised:
                    _ = _compile_java(source.format(body=body), _builder_methods())
                self.assertIn(message, str(raised.exception))

    def test_rejects_duplicate_keywords_before_lookup(self) -> None:
        expression = ast.parse('builder.show(title="t")').body[0]
        self.assertIsInstance(expression, ast.Expr)
        assert isinstance(expression, ast.Expr)
        call = expression.value
        self.assertIsInstance(call, ast.Call)
        assert isinstance(call, ast.Call)
        call.keywords.append(ast.keyword(arg="title", value=ast.Constant(value="u")))
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            database = root / "jars.db"
            _alias_catalog(database)
            source = root / "Host.py"
            output = root / "Host.j"
            _ = source.write_text("class Host:\n    pass\n")
            catalog = JarCatalog(database)
            try:
                compiler = _Compiler(
                    source,
                    output,
                    ast.parse(source.read_text()),
                    catalog,
                    {},
                )
                with self.assertRaises(JasminCompilerError) as raised:
                    _guard_builtin_keywords(compiler, call)
            finally:
                catalog.close()
        self.assertIn("duplicate keyword argument 'title'", str(raised.exception))

    def test_rejects_keywords_on_append_suppress_and_super(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            database = root / "jars.db"
            _alias_catalog(database)
            _collection_catalog(database)
            source = root / "src" / "Host.py"
            source.parent.mkdir(parents=True)
            _ = source.write_text(
                "\n".join(
                    (
                        "class Host:",
                        "    def run(self) -> None:",
                        '        items = ["a"]',
                        '        items.append(item="b")',
                        "",
                    )
                )
            )
            output = root / "Host.j"
            catalog = JarCatalog(database)
            try:
                with self.assertRaises(JasminCompilerError) as appended:
                    compile_py2j(source, output, catalog, {})
            finally:
                catalog.close()
        self.assertIn("a list has no append()", str(appended.exception))
        with self.assertRaises(JasminCompilerError) as suppressed:
            _ = _compiled_with_stdlib(
                "\n".join(
                    (
                        "from contextlib import suppress",
                        "from py2apk import Error",
                        "",
                        "class Host:",
                        "    def run(self) -> None:",
                        "        with suppress(kind=Error):",
                        "            raise Error()",
                        "",
                    )
                )
            )
        self.assertIn("keyword arguments are unsupported", str(suppressed.exception))
        with self.assertRaises(JasminCompilerError) as parent:
            _ = _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def run(self) -> None:",
                        "        super(kind=1)",
                        "",
                    )
                )
            )
        self.assertIn("keyword arguments are unsupported", str(parent.exception))


_BUILDER_SET_TITLE = "setTitle(Ljava/lang/String;)Ldemo/Builder;"
_BUILDER_FORMAT = "format(Ljava/lang/String;I)Ljava/lang/String;"
_BUILDER_INIT = "<init>(Ljava/lang/String;)V"
_BASE_GREET = "greet(Ljava/lang/String;)V"


def _min_api_source(body: str, base: bool = False) -> str:
    header = "class Host(Base):" if base else "class Host:"
    return "\n".join(
        (
            "from demo import Base",
            "from demo import Builder",
            "",
            header,
            "    def run(self, builder: Builder, label: str) -> None:",
            f"        {body}",
            "",
        )
    )


class MinApiTests(unittest.TestCase):
    def _rejection(self, source: str, api_levels: list[tuple[str, str, int]]) -> str:
        with self.assertRaises(JasminCompilerError) as raised:
            _ = _compile_java(
                source,
                _builder_methods(),
                extras=_CatalogExtras(api_levels=api_levels, min_api=21),
            )
        return str(raised.exception)

    def test_rejects_a_method_newer_than_min_api(self) -> None:
        message = self._rejection(
            _min_api_source("builder.setTitle(label)"),
            [("demo/Builder", _BUILDER_SET_TITLE, 26)],
        )

        self.assertIn(
            "demo.Builder.setTitle requires API 26, minSdkVersion is 21", message
        )
        self.assertIn("Host.py:6: ", message)

    def test_accepts_a_method_at_or_below_min_api(self) -> None:
        text = _compile_java(
            _min_api_source("builder.setTitle(label)"),
            _builder_methods(),
            extras=_CatalogExtras(
                api_levels=[("demo/Builder", _BUILDER_SET_TITLE, 26)],
                min_api=26,
            ),
        )

        self.assertIn("invokevirtual demo/Builder/setTitle", text)

    def test_accepts_a_member_absent_from_the_table(self) -> None:
        text = _compile_java(
            _min_api_source("builder.setTitle(label)"),
            _builder_methods(),
            extras=_CatalogExtras(
                api_levels=[("demo/Builder", "unrelated()V", 26)],
                min_api=1,
            ),
        )

        self.assertIn("invokevirtual demo/Builder/setTitle", text)

    def test_skips_the_check_without_min_api(self) -> None:
        text = _compile_java(
            _min_api_source("builder.setTitle(label)"),
            _builder_methods(),
            extras=_CatalogExtras(
                api_levels=[("demo/Builder", _BUILDER_SET_TITLE, 26)],
                min_api=None,
            ),
        )

        self.assertIn("invokevirtual demo/Builder/setTitle", text)

    def test_checks_constructors(self) -> None:
        message = self._rejection(
            _min_api_source('made = Builder(title="hi")'),
            [("demo/Builder", _BUILDER_INIT, 26)],
        )

        self.assertIn("demo.Builder.<init> requires API 26", message)

    def test_checks_static_calls(self) -> None:
        message = self._rejection(
            _min_api_source('label = Builder.format("n", 4)'),
            [("demo/Builder", _BUILDER_FORMAT, 26)],
        )

        self.assertIn("demo.Builder.format requires API 26", message)

    def test_checks_super_calls(self) -> None:
        message = self._rejection(
            _min_api_source("super().greet(label)", base=True),
            [("demo/Base", _BASE_GREET, 26)],
        )

        self.assertIn("demo.Base.greet requires API 26", message)

    def test_never_checks_project_local_methods(self) -> None:
        text = _compile_java(
            "\n".join(
                (
                    "class Host:",
                    "    def paint(self, title: str) -> None:",
                    "        pass",
                    "",
                    "    def run(self, label: str) -> None:",
                    "        self.paint(label)",
                    "",
                )
            ),
            [],
            extras=_CatalogExtras(
                api_levels=[("Host", "paint(Ljava/lang/String;)V", 99)],
                min_api=21,
            ),
        )

        self.assertIn("invokevirtual Host/paint(Ljava/lang/String;)V", text)


_FIELD_CASES: tuple[
    tuple[str, str, list[tuple[str, str, int]], int | None, str | None], ...
] = (
    (
        "rejects newer static field read",
        "value: int = Builder.FLAG",
        [("demo/Builder", "FLAG", 26)],
        21,
        "Host.py:6: demo.Builder.FLAG requires API 26, minSdkVersion is 21",
    ),
    (
        "rejects newer static field read in type query",
        "value = Builder.FLAG",
        [("demo/Builder", "FLAG", 26)],
        21,
        "Host.py:6: demo.Builder.FLAG requires API 26, minSdkVersion is 21",
    ),
    (
        "accepts static field at min_api",
        "value: int = Builder.FLAG",
        [("demo/Builder", "FLAG", 26)],
        26,
        None,
    ),
    (
        "accepts static field absent from table",
        "value: int = Builder.OLD_FLAG",
        [("demo/Builder", "FLAG", 26)],
        1,
        None,
    ),
    (
        "skips field check without min_api",
        "value: int = Builder.FLAG",
        [("demo/Builder", "FLAG", 26)],
        None,
        None,
    ),
    (
        "non-static catalog field behavior unchanged",
        "value: int = Builder.INSTANCE",
        [("demo/Builder", "INSTANCE", 30)],
        21,
        "unknown static field demo/Builder.INSTANCE",
    ),
)

_CLASS_CASES: tuple[
    tuple[str, str, list[tuple[str, str, int]], int | None, str | None], ...
] = (
    (
        "parameter annotation",
        "from demo import Builder\n\nclass Host:\n    def run(self, builder: Builder) -> None:\n        pass\n",
        [("demo/Builder", API_CLASS_MEMBER, 26)],
        21,
        "Host.py:4: demo.Builder requires API 26, minSdkVersion is 21",
    ),
    (
        "return annotation",
        "from java.lang import Object\nfrom demo import Builder\n\nclass Host:\n    def run(self, raw: Object) -> Builder:\n        return raw\n",
        [("demo/Builder", API_CLASS_MEMBER, 26)],
        21,
        "Host.py:5: demo.Builder requires API 26, minSdkVersion is 21",
    ),
    (
        "typing cast",
        "from typing import cast\nfrom java.lang import Object\nfrom demo import Builder\n\nclass Host:\n    def run(self, raw: Object) -> None:\n        item = cast(Builder, raw)\n",
        [("demo/Builder", API_CLASS_MEMBER, 26)],
        21,
        "Host.py:7: demo.Builder requires API 26, minSdkVersion is 21",
    ),
    (
        "class base",
        "from demo import Base\n\nclass Host(Base):\n    def run(self) -> None:\n        pass\n",
        [("demo/Base", API_CLASS_MEMBER, 26)],
        21,
        "Host.py:3: demo.Base requires API 26, minSdkVersion is 21",
    ),
    (
        "except type",
        "from demo import Problem\n\nclass Host:\n    def run(self) -> None:\n        try:\n            pass\n        except Problem:\n            pass\n",
        [("demo/Problem", API_CLASS_MEMBER, 26)],
        21,
        "Host.py:7: demo.Problem requires API 26, minSdkVersion is 21",
    ),
    (
        "string annotation preserves source line",
        'from demo import Builder\n\nclass Host:\n    def ok(self) -> None:\n        pass\n\n    def run(self, builder: "Builder") -> None:\n        pass\n',
        [("demo/Builder", API_CLASS_MEMBER, 26)],
        21,
        "Host.py:7: demo.Builder requires API 26, minSdkVersion is 21",
    ),
    (
        "class error wins before member error",
        _min_api_source("builder.setTitle(label)"),
        [
            ("demo/Builder", API_CLASS_MEMBER, 26),
            ("demo/Builder", _BUILDER_SET_TITLE, 28),
        ],
        21,
        "Host.py:5: demo.Builder requires API 26, minSdkVersion is 21",
    ),
    (
        "nested class checks outermost only when newer",
        "from demo import Outer\n\nclass Host:\n    def run(self, item: Outer.Inner) -> None:\n        pass\n",
        [("demo/Outer$Inner", API_CLASS_MEMBER, 26)],
        21,
        "Host.py:4: demo.Outer$Inner requires API 26, minSdkVersion is 21",
    ),
    (
        "nested class ignores intermediate qualifier",
        "from demo import Outer\n\nclass Host:\n    def run(self, item: Outer.Inner) -> None:\n        pass\n",
        [
            ("demo/Outer", API_CLASS_MEMBER, 30),
            ("demo/Outer$Inner", API_CLASS_MEMBER, 21),
        ],
        21,
        None,
    ),
    (
        "accepts class at min_api",
        "from demo import Builder\n\nclass Host:\n    def run(self, builder: Builder) -> None:\n        pass\n",
        [("demo/Builder", API_CLASS_MEMBER, 26)],
        26,
        None,
    ),
    (
        "accepts class absent from table",
        "from demo import Builder\n\nclass Host:\n    def run(self, builder: Builder) -> None:\n        pass\n",
        [("demo/Base", API_CLASS_MEMBER, 26)],
        1,
        None,
    ),
    (
        "skips class check without min_api",
        "from demo import Builder\n\nclass Host:\n    def run(self, builder: Builder) -> None:\n        pass\n",
        [("demo/Builder", API_CLASS_MEMBER, 26)],
        None,
        None,
    ),
)


@dataclass(frozen=True)
class _ApiCheck:
    """One min_api case: the source, its catalog rows and the expected result."""

    source: str
    api_levels: list[tuple[str, str, int]]
    min_api: int | None
    expected_error: str | None
    expected_jasmin: str
    fields: list[tuple[str, str, str, int]] | None = None


class MinApiFieldAndClassTests(unittest.TestCase):
    def _check_case(self, check: _ApiCheck) -> None:
        if check.expected_error is not None:
            with self.assertRaises(JasminCompilerError) as raised:
                _ = _compile_java(
                    check.source,
                    _builder_methods(),
                    extras=_CatalogExtras(
                        api_levels=check.api_levels,
                        min_api=check.min_api,
                        fields=check.fields,
                    ),
                )
            self.assertIn(check.expected_error, str(raised.exception))
            return
        text = _compile_java(
            check.source,
            _builder_methods(),
            extras=_CatalogExtras(
                api_levels=check.api_levels,
                min_api=check.min_api,
                fields=check.fields,
            ),
        )
        self.assertIn(check.expected_jasmin, text)

    def test_field_reads(self) -> None:
        fields = [
            ("demo/Builder", "FLAG", "I", 1),
            ("demo/Builder", "OLD_FLAG", "I", 1),
            ("demo/Builder", "INSTANCE", "I", 0),
        ]
        for label, statement, api_levels, min_api, expected_error in _FIELD_CASES:
            with self.subTest(label):
                self._check_case(
                    _ApiCheck(
                        _min_api_source(statement),
                        api_levels,
                        min_api,
                        expected_error,
                        "getstatic demo/Builder/",
                        fields,
                    )
                )

    def test_class_references(self) -> None:
        for label, source, api_levels, min_api, expected_error in _CLASS_CASES:
            with self.subTest(label):
                self._check_case(
                    _ApiCheck(
                        source,
                        api_levels,
                        min_api,
                        expected_error,
                        ".class public Host",
                    )
                )

    def test_never_checks_project_local_fields_or_classes(self) -> None:
        text = _compile_java(
            "import Constants\nfrom Helper import Helper\n\nclass Host:\n"
            "    def run(self, item: Helper) -> int:\n"
            "        return Constants.FLAG + item.count\n",
            [],
            extra={
                "Constants.py": "FLAG: int = 1\n",
                "Helper.py": (
                    "class Helper:\n    count: int\n\n"
                    "    def value(self) -> int:\n        return self.count\n"
                ),
            },
            extras=_CatalogExtras(
                api_levels=[
                    ("Constants", API_CLASS_MEMBER, 99),
                    ("Constants", "FLAG", 99),
                    ("Helper", API_CLASS_MEMBER, 99),
                    ("Helper", "count", 99),
                    ("Host", API_CLASS_MEMBER, 99),
                ],
                min_api=21,
            ),
        )
        self.assertIn("getstatic Constants/FLAG I", text)
        self.assertIn("getfield Helper/count I", text)
