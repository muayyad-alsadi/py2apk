from __future__ import annotations

import ast
import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from _compile_helpers import (
    _alias_catalog,
    _compiled_class,
)
from test_cli_compile_arithmetic import _method

from Py2APK.cli_compile import compile_project
from Py2APK.compiler_j import JasminCompilerError, compile_py2j
from Py2APK.compiler_j.types import (
    _parse_format_spec,
    _parse_percent_template,
    _plan_format_spec,
)
from Py2APK.jar_index import JarCatalog
from Py2APK.stdlib_cache import ensure_stdlib_jasmin

_QUOTED_SPLIT = (
    "java/util/regex/Pattern/quote",
    "iconst_m1",
    "java/lang/String/split(Ljava/lang/String;I)[Ljava/lang/String;",
)
_REGEX_SPLIT = "java/lang/String/split(Ljava/lang/String;)[Ljava/lang/String;"
_STR_JOIN = (
    "invokestatic py2apk/str_join"
    "(Ljava/lang/String;[Ljava/lang/String;)Ljava/lang/String;"
)


def _host(statement: str, parameters: str = "text: str") -> str:
    return "\n".join(
        (
            "class Host:",
            f"    def run(self, {parameters}) -> None:",
            f"        {statement}",
            "",
        )
    )


class AliasLoweringTests(unittest.TestCase):
    def test_lowers_fstrings_builtins_and_constant_comparisons(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            database = root / "jars.db"
            _alias_catalog(database)
            source = root / "src" / "Sample.py"
            source.parent.mkdir(parents=True)
            _ = source.write_text(
                "\n".join(
                    (
                        "from java.lang import CharSequence, String",
                        "",
                        "class Sample:",
                        "    def run(self, latitude: double, count: int, label: str) -> None:",
                        '        plain = f"https://example.test/?lat={latitude}&n={count}"',
                        '        shaped = f"{label}-{count:04d}-{latitude:.2f}"',
                        '        padded = f"{count:04d}%"',
                        "        text = str(count)",
                        "        same = String.valueOf(count)",
                        "        number = int(label)",
                        "        width = float(label)",
                        "        height = double(label)",
                        "        size = len(label)",
                        '        items = ["a", "b"]',
                        "        count_items = len(items)",
                        "        magnitude = abs(count)",
                        "        smaller = min(count, 2)",
                        "        larger = max(count, 2)",
                        "        upper = label.upper()",
                        "        lower = label.lower()",
                        "        stripped = label.strip()",
                        '        ended = label.endswith("z")',
                        '        found = label.find("a")',
                        '        changed = label.replace("a", "b")',
                        '        parts = label.split(",")',
                        "",
                        "    def compare(self, left: int, right: int) -> None:",
                        "        if left == 1:",
                        "            pass",
                        "        if 1 == left:",
                        "            pass",
                        "        if left == right:",
                        "            pass",
                        "        if left != 1:",
                        "            pass",
                        "",
                        "    def match(self, folded: str) -> None:",
                        '        if folded == "commons":',
                        "            pass",
                        '        if folded != "commons":',
                        "            pass",
                        "",
                        "    def missing(self, folded: str) -> None:",
                        "        if folded == None:",
                        "            pass",
                        "",
                        "    def mixed(self, folded: str, count: int) -> None:",
                        "        if folded == count:",
                        "            pass",
                        "",
                        "    def widths(self, width: float, height: double, count: int) -> None:",
                        "        if width == 1.0:",
                        "            pass",
                        "        if height == count:",
                        "            pass",
                        "",
                        "    def greet(self, name: CharSequence) -> None:",
                        "        size = len(name)",
                        '        message = f"Hello, {name}"',
                        "",
                        "    def blanks(self, name: CharSequence, items: list[str]) -> None:",
                        "        if not name:",
                        "            pass",
                        "        if not items:",
                        "            pass",
                        "",
                    )
                )
            )
            output = root / ".py2apk" / "j" / "Sample.j"
            catalog = JarCatalog(database)
            try:
                compile_py2j(source, output, catalog, {})
            finally:
                catalog.close()
            jasmin = output.read_text()
            compare = jasmin.split(".method public compare", 1)[1].split(
                ".end method", 1
            )[0]
            run = jasmin.split(".method public run", 1)[1].split(".end method", 1)[0]

            self.assertIn("new java/lang/StringBuilder", run)
            self.assertIn(
                "invokevirtual java/lang/StringBuilder/append(Ljava/lang/String;)Ljava/lang/StringBuilder;",
                run,
            )
            self.assertIn(
                "invokevirtual java/lang/StringBuilder/append(D)Ljava/lang/StringBuilder;",
                run,
            )
            self.assertIn(
                "invokevirtual java/lang/StringBuilder/append(I)Ljava/lang/StringBuilder;",
                run,
            )
            self.assertIn(
                "invokevirtual java/lang/StringBuilder/toString()Ljava/lang/String;",
                run,
            )
            self.assertIn('ldc "%04d"', run)
            self.assertIn("invokestatic py2apk/fmt_float", run)
            self.assertIn('ldc "%04d%%"', run)
            self.assertIn("getstatic java/util/Locale/ROOT Ljava/util/Locale;", run)
            self.assertIn(
                "invokestatic java/lang/String/format(Ljava/util/Locale;Ljava/lang/String;[Ljava/lang/Object;)Ljava/lang/String;",
                run,
            )
            self.assertEqual(
                run.count("invokestatic java/lang/String/valueOf(I)Ljava/lang/String;"),
                2,
            )
            self.assertIn(
                "invokestatic java/lang/Integer/parseInt(Ljava/lang/String;)I", run
            )
            self.assertIn(
                "invokestatic java/lang/Float/parseFloat(Ljava/lang/String;)F", run
            )
            self.assertIn(
                "invokestatic java/lang/Double/parseDouble(Ljava/lang/String;)D", run
            )
            self.assertIn("invokevirtual java/lang/String/length()I", run)
            self.assertIn("arraylength", run)
            self.assertIn("invokestatic java/lang/Math/abs(I)I", run)
            self.assertIn("invokestatic java/lang/Math/min(II)I", run)
            self.assertIn("invokestatic java/lang/Math/max(II)I", run)
            self.assertIn(
                "invokevirtual java/lang/String/toUpperCase()Ljava/lang/String;", run
            )
            self.assertIn(
                "invokevirtual java/lang/String/toLowerCase()Ljava/lang/String;", run
            )
            self.assertIn(
                "invokevirtual java/lang/String/trim()Ljava/lang/String;", run
            )
            self.assertIn(
                "invokevirtual java/lang/String/endsWith(Ljava/lang/String;)Z", run
            )
            self.assertIn(
                "invokevirtual java/lang/String/indexOf(Ljava/lang/String;)I", run
            )
            self.assertIn(
                "invokevirtual java/lang/String/replace(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;",
                run,
            )
            self.assertIn("invokestatic java/util/regex/Pattern/quote", run)
            self.assertIn("iconst_m1", run)
            self.assertIn(
                "invokevirtual java/lang/String/split(Ljava/lang/String;I)[Ljava/lang/String;",
                run,
            )
            self.assertNotIn(
                "invokevirtual java/lang/String/split(Ljava/lang/String;)[Ljava/lang/String;",
                run,
            )
            self.assertEqual(compare.count("iconst_1\n    iload 1\n    if_icmpne"), 2)
            self.assertIn("iconst_1\n    iload 1\n    if_icmpeq", compare)
            self.assertIn("iload 1\n    iload 2\n    if_icmpne", compare)
            match = jasmin.split(".method public match", 1)[1].split(".end method", 1)[
                0
            ]
            self.assertIn(
                "invokevirtual java/lang/Object/equals(Ljava/lang/Object;)Z", match
            )
            self.assertIn("ifnull", match)
            self.assertIn("ifeq", match)
            self.assertIn("ifne", match)
            missing = jasmin.split(".method public missing", 1)[1].split(
                ".end method", 1
            )[0]
            self.assertIn("aconst_null", missing)
            self.assertIn("ifnull", missing)
            self.assertIn(
                "invokevirtual java/lang/Object/equals(Ljava/lang/Object;)Z", missing
            )
            mixed = jasmin.split(".method public mixed", 1)[1].split(".end method", 1)[
                0
            ]
            self.assertNotIn("equals", mixed)
            self.assertIn("pop", mixed)
            widths = jasmin.split(".method public widths", 1)[1].split(
                ".end method", 1
            )[0]
            self.assertIn("fcmpg", widths)
            self.assertIn("i2d", widths)
            self.assertIn("dcmpg", widths)
            greet = jasmin.split(".method public greet", 1)[1].split(".end method", 1)[
                0
            ]
            self.assertIn("invokeinterface java/lang/CharSequence/length()I 1", greet)
            self.assertIn(
                "invokevirtual java/lang/StringBuilder/append(Ljava/lang/CharSequence;)Ljava/lang/StringBuilder;",
                greet,
            )
            blanks = jasmin.split(".method public blanks", 1)[1].split(
                ".end method", 1
            )[0]
            self.assertIn("ifnull", blanks)
            self.assertIn("invokeinterface java/lang/CharSequence/length()I 1", blanks)
            self.assertIn("arraylength", blanks)
            denied = _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def run(self, count: int) -> None:",
                        "        if not count:",
                        "            pass",
                        "",
                    )
                )
            )
            self.assertIn("ifne", denied)
            self.assertNotIn("iconst", denied)

    def test_rejects_unsupported_format_specs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            database = root / "jars.db"
            _alias_catalog(database)
            cases = (
                ('text = f"{count:n}"', "'n'"),
                ('text = f"{count:z.2f}"', "'z'"),
                ('text = f"{count:s}"', "format code 's'"),
                ('text = f"{count:.2d}"', "precision not allowed"),
                ('text = f"{label:=5s}"', "'=' alignment"),
                ('text = f"{label:d}"', "format code 'd'"),
                ('text = f"{count:{width}<5d}"', "invalid format spec"),
            )
            for statement, expected in cases:
                with self.subTest(statement=statement):
                    source = root / "src" / "Bad.py"
                    source.parent.mkdir(parents=True, exist_ok=True)
                    _ = source.write_text(
                        "\n".join(
                            (
                                "class Bad:",
                                "    def run(self, count: int, width: int, label: str) -> None:",
                                f"        {statement}",
                                "",
                            )
                        ),
                        encoding="utf-8",
                    )
                    catalog = JarCatalog(database)
                    try:
                        with self.assertRaises(JasminCompilerError) as raised:
                            compile_py2j(source, root / "Bad.j", catalog, {})
                    finally:
                        catalog.close()
                    self.assertIn(expected, str(raised.exception))

    def test_type_checking_builtin_annotation_stays_primitive(self) -> None:
        text = _compiled_class(
            "\n".join(
                (
                    "from typing import TYPE_CHECKING",
                    "",
                    "if TYPE_CHECKING:",
                    "    double: float",
                    "",
                    "class Host:",
                    "    def widen(self, latitude: double) -> double:",
                    "        return double(1)",
                    "",
                )
            )
        )
        self.assertIn("widen(D)D", text)
        self.assertIn("i2d", text)
        module_level = _compiled_class(
            "\n".join(
                (
                    "double = float",
                    "",
                    "class Host:",
                    "    def widen(self, latitude: double) -> double:",
                    "        return double(1)",
                    "",
                )
            )
        )
        self.assertIn("widen(D)D", module_level)
        self.assertIn("i2d", module_level)

    def test_conditional_expression_branches_on_the_truth_test(self) -> None:
        text = _compiled_class(
            "\n".join(
                (
                    "class Host:",
                    "    def greet(self, name: str) -> str:",
                    '        return f"Hello, {name}" if name else "Hello, world"',
                    "",
                )
            )
        )
        self.assertIn("Hello, world", text)
        self.assertIn("Hello, ", text)
        self.assertIn("goto", text)
        false_arm = text.index("Hello, world")
        self.assertLess(text.index("ifeq"), false_arm)


class StringSplitJoinTests(unittest.TestCase):
    def test_quotes_a_literal_split_separator(self) -> None:
        body = _method(
            _compiled_class(_host('parts = label.split("|")', "label: str")),
            "run",
        )
        for snippet in _QUOTED_SPLIT:
            self.assertIn(snippet, body)
        self.assertNotIn(_REGEX_SPLIT, body)

    def test_nonliteral_split_stays_a_regex(self) -> None:
        body = _method(
            _compiled_class(_host("parts = text.split(sep)", "text: str, sep: str")),
            "run",
        )
        self.assertIn(_REGEX_SPLIT, body)
        self.assertNotIn("Pattern/quote", body)

    def test_rejects_unsupported_split_forms(self) -> None:
        cases = (
            ("text.split()", "text: str", "split needs a separator"),
            ("text.split(None)", "text: str", "split(None) is unsupported"),
            ('text.split("")', "text: str", "empty separator"),
            ('text.split(",", 1)', "text: str", "split maxsplit is unsupported"),
            ('text.split(sep=",")', "text: str", "split keywords are unsupported"),
        )
        for statement, parameters, message in cases:
            with self.subTest(statement=statement):
                with self.assertRaises(JasminCompilerError) as raised:
                    _compiled_class(_host(statement, parameters))
                self.assertIn(message, str(raised.exception))

    def test_joins_a_str_list_or_tuple(self) -> None:
        jasmin = _compiled_class(
            "\n".join(
                (
                    "class Host:",
                    "    def listed(self) -> str:",
                    '        return ",".join(["a", "b"])',
                    "",
                    "    def tupled(self) -> str:",
                    '        return ",".join(("a", "b"))',
                    "",
                )
            )
        )
        for name in ("listed", "tupled"):
            body = _method(jasmin, name)
            self.assertIn(_STR_JOIN, body)
            self.assertNotIn("String/join", body)
            self.assertLess(body.index('ldc ","'), body.index("anewarray"))
            self.assertLess(body.index("anewarray"), body.index("py2apk/str_join"))

    def test_join_of_a_stored_list_stays_an_array_until_append(self) -> None:
        jasmin = _compiled_class(
            "\n".join(
                (
                    "class Host:",
                    "    def grown(self) -> str:",
                    '        parts = ["a"]',
                    '        parts.append("b")',
                    '        return ",".join(parts)',
                    "",
                    "    def fresh(self) -> str:",
                    '        parts = ["a", "b"]',
                    '        return ",".join(parts)',
                    "",
                )
            ),
            collections=True,
        )
        grown = _method(jasmin, "grown")
        fresh = _method(jasmin, "fresh")
        self.assertIn("ArrayList/toArray", grown)
        self.assertIn("py2apk/str_join", grown)
        self.assertNotIn("ArrayList", fresh)
        self.assertIn("py2apk/str_join", fresh)

    def test_rejects_join_of_non_str_or_empty_sequences(self) -> None:
        with self.assertRaises(JasminCompilerError) as numbers:
            _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def run(self) -> str:",
                        '        return ",".join([1, 2])',
                        "",
                    )
                )
            )
        self.assertIn("join needs a list or tuple of str", str(numbers.exception))
        with self.assertRaises(JasminCompilerError) as items:
            _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def run(self, items: list[int]) -> str:",
                        '        return ",".join(items)',
                        "",
                    )
                )
            )
        self.assertIn("join needs a list or tuple of str", str(items.exception))
        with self.assertRaises(JasminCompilerError) as empty:
            _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def run(self) -> str:",
                        '        return ",".join([])',
                        "",
                    )
                )
            )
        self.assertIn("an empty list has no element type", str(empty.exception))


def _cpython_format(value: object, spec: str) -> str:
    return format(value, spec)


def _cpython_percent(template: str, value: object) -> str:
    return template % value


class FormatSpecParserTests(unittest.TestCase):
    def test_parses_and_plans_accepted_specs(self) -> None:
        cases = (
            ("s", "Ljava/lang/String;", "java", "%s"),
            ("10s", "Ljava/lang/String;", "fmt_str", None),
            ("*^10.4s", "Ljava/lang/String;", "fmt_str", None),
            (".3", "Ljava/lang/String;", "fmt_str", None),
            ("d", "I", "java", "%d"),
            ("04d", "I", "java", "%04d"),
            ("+d", "I", "java", "%+d"),
            (" d", "I", "java", "% d"),
            ("<6d", "I", "java", "%-6d"),
            ("-d", "I", "java", "%d"),
            (",d", "I", "fmt_int", None),
            ("_d", "I", "fmt_int", None),
            ("#08x", "I", "fmt_int", None),
            ("#_b", "I", "fmt_int", None),
            ("#o", "I", "fmt_int", None),
            ("=08d", "I", "fmt_int", None),
            ("*^8d", "I", "fmt_int", None),
            ("c", "I", "fmt_char", None),
            (">4c", "I", "fmt_char", None),
            (".2f", "I", "fmt_float", None),
            (".2f", "Z", "fmt_float", None),
            ("d", "Z", "fmt_int", None),
            (".2f", "F", "fmt_float", None),
            ("10.2f", "D", "fmt_float", None),
            ("#.3g", "D", "fmt_float", None),
            (",.2%", "D", "fmt_float", None),
            ("E", "D", "fmt_float", None),
            ("F", "D", "fmt_float", None),
            ("G", "D", "fmt_float", None),
        )
        for text, descriptor, expected_kind, expected_java in cases:
            with self.subTest(spec=text, descriptor=descriptor):
                parsed = _parse_format_spec([text])
                plan = _plan_format_spec(parsed, descriptor)
                self.assertEqual(plan.kind, expected_kind)
                self.assertEqual(plan.java_pattern, expected_java)

    def test_rejects_malformed_and_unsupported_specs(self) -> None:
        parse_errors = (
            "z.2f",
            "n",
            "++d",
            "##x",
            "d+",
            ".f",
            ".",
            "10.2.3f",
            "q",
            "10q",
            "<^<5d",
            ",_d",
        )
        for text in parse_errors:
            with self.subTest(parse_error=text), self.assertRaises(ValueError):
                _ = _parse_format_spec([text])

        nested_bad = ast.FormattedValue(
            value=ast.Name(id="w", ctx=ast.Load()), conversion=-1, format_spec=None
        )
        for tokens in (
            [nested_bad, "<5d"],
            ["1", nested_bad, "d"],
            [".1", nested_bad, "f"],
            ["5", nested_bad],
        ):
            with self.subTest(nested_bad=tokens), self.assertRaises(ValueError):
                _ = _parse_format_spec(tokens)

        plan_errors = (
            ("s", "I"),
            ("s", "Z"),
            ("s", "F"),
            ("s", "D"),
            (".2d", "I"),
            (".2x", "I"),
            (",x", "I"),
            (",b", "I"),
            (",o", "I"),
            ("+c", "I"),
            ("#c", "I"),
            ("04c", "I"),
            (",c", "I"),
            ("=4c", "I"),
            (".1c", "I"),
            ("d", "F"),
            ("x", "D"),
            ("c", "D"),
            ("=5s", "Ljava/lang/String;"),
            ("+s", "Ljava/lang/String;"),
            ("#s", "Ljava/lang/String;"),
            (",s", "Ljava/lang/String;"),
            ("d", "Ljava/lang/String;"),
            ("s", "null"),
            ("5", "null"),
            ("s", "[B"),
            ("s", "Ljava/lang/Object;"),
        )
        for text, descriptor in plan_errors:
            with self.subTest(spec=text, descriptor=descriptor):
                parsed = _parse_format_spec([text])
                with self.assertRaises(ValueError):
                    _ = _plan_format_spec(parsed, descriptor)

    def test_percent_template_parser(self) -> None:
        parts = _parse_percent_template("a=%04d%% b=%-8.2f c=%#x")
        self.assertEqual(len(parts), 6)
        self.assertEqual(parts[0].literal, "a=")
        self.assertIsNotNone(parts[1].spec)
        self.assertEqual(parts[2].literal, "% b=")
        for bad in (
            "%",
            "%b",
            "%(name)s",
            "%*d",
            "%.*f",
            "%ld",
            "%hd",
            "%Lf",
            "%q",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                _ = _parse_percent_template(bad)


class FormatSpecCompileTests(unittest.TestCase):
    def test_stdlib_cache_builds_format_helpers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary) / "stdlib_j"
            _ = ensure_stdlib_jasmin(out)
            py2apk_j = (out / "py2apk.j").read_text(encoding="utf-8")
            for name in (
                "fmt_bool",
                "fmt_nonneg",
                "fmt_pad",
                "fmt_str",
                "fmt_repr_str",
                "fmt_char",
                "fmt_pct_char_str",
                "fmt_int",
                "fmt_float",
                "fmt_float_to_int",
            ):
                self.assertIn(f".method public static {name}", py2apk_j)

    def test_attribute_index_call_fields_and_conversions(self) -> None:
        source = (
            "class UserRecord:\n"
            "    title: str\n\n"
            "class FormatterHost:\n"
            "    def read_code(self) -> int:\n"
            "        return 7\n\n"
            "    def format_all(self, rec: UserRecord, seq: list[int], active: bool) -> str:\n"
            '        first = f"{rec.title}|{seq[0]:04d}|{self.read_code():+d}"\n'
            '        second = f"{rec.title!r:>10}|{active}|{None}|{active!s}"\n'
            "        return first + second\n"
        )
        body = _method(_compiled_class(source, "FormatterHost"), "format_all")
        for needle in (
            "getfield UserRecord/title Ljava/lang/String;",
            "invokestatic py2apk/fmt_repr_str",
            "invokestatic py2apk/fmt_bool",
            'ldc "None"',
        ):
            self.assertIn(needle, body)
        self.assertEqual(body.count("invokevirtual FormatterHost/read_code()I"), 1)

    def test_nested_width_and_precision_single_eval_and_order(self) -> None:
        jasmin = _compiled_class(
            "\n".join(
                (
                    "class Host:",
                    "    def val(self) -> double:",
                    "        return double(3)",
                    "",
                    "    def w(self) -> int:",
                    "        return 8",
                    "",
                    "    def p(self) -> int:",
                    "        return 2",
                    "",
                    "    def run(self) -> str:",
                    '        return f"{self.val():{self.w()}.{self.p()}f}"',
                    "",
                )
            )
        )
        run = _method(jasmin, "run")
        i_val = run.index("invokevirtual Host/val()D")
        i_w = run.index("invokevirtual Host/w()I")
        i_p = run.index("invokevirtual Host/p()I")
        self.assertLess(i_val, i_w)
        self.assertLess(i_w, i_p)
        self.assertEqual(run.count("invokevirtual Host/val()D"), 1)
        self.assertEqual(run.count("invokevirtual Host/w()I"), 1)
        self.assertEqual(run.count("invokevirtual Host/p()I"), 1)
        self.assertEqual(run.count("invokestatic py2apk/fmt_nonneg(I)I"), 2)

    def test_rejects_invalid_conversions_and_nested_types(self) -> None:
        cases = (
            ('x = f"{val!r}"', "val: double", "!r conversion"),
            ('x = f"{val!a}"', "val: float", "!a conversion"),
            ('x = f"{raw!s}"', "raw: bytes", "!s conversion"),
            ('x = f"{raw!r}"', "raw: bytes", "!r conversion"),
            ('x = f"{count!s:04d}"', "count: int", "format code 'd'"),
            ('x = f"{count:{label}d}"', "count: int, label: str", "requires int"),
            ('x = f"{val:.{label}f}"', "val: double, label: str", "requires int"),
            ('x = f"{None:s}"', "count: int", "None"),
            ('x = f"{raw:s}"', "raw: bytes", "format spec"),
        )
        for statement, params, expected in cases:
            with self.subTest(statement=statement):
                with self.assertRaises(JasminCompilerError) as raised:
                    _ = _compiled_class(_host(statement, params))
                self.assertIn(expected, str(raised.exception))

    def test_percent_formatting_lowering_and_rejections(self) -> None:
        jasmin = _compiled_class(
            "\n".join(
                (
                    "class Host:",
                    "    def run(self, count: int, label: str, rate: double) -> str:",
                    '        a = "n=%04d" % count',
                    '        b = "%s=%#x %%.2f" % (label, count)',
                    '        c = "rate=%.2f" % (rate,)',
                    '        d = "100%%" % ()',
                    "        return a + b + c + d",
                    "",
                )
            )
        )
        run = _method(jasmin, "run")
        self.assertIn("getstatic java/util/Locale/ROOT Ljava/util/Locale;", run)
        self.assertIn('ldc "n=%04d"', run)
        self.assertIn("invokestatic py2apk/fmt_int", run)
        self.assertIn("invokestatic py2apk/fmt_float", run)
        self.assertIn('ldc "100%"', run)

        bad_cases = (
            ('x = tmpl % count', "tmpl: str, count: int", "string literal template"),
            ('x = b"%d" % count', "count: int", "bytes percent"),
            ('x = "%b" % count', "count: int", "%b"),
            ('x = "%(k)s" % label', "label: str", "mapping keys"),
            ('x = "%*d" % (4, count)', "count: int", "'*' width"),
            ('x = "%.*f" % (2, rate)', "rate: double", "'*' precision"),
            ('x = "%ld" % count', "count: int", "length modifiers"),
            ('x = "%d %d" % count', "count: int", "not enough arguments"),
            ('x = "%d %d" % (count,)', "count: int", "not enough arguments"),
            ('x = "%d" % (count, count)', "count: int", "not all arguments"),
            ('x = "plain" % count', "count: int", "not all arguments"),
            ('x = "%d" % label', "label: str", "not supported for str"),
            ('x = "%r" % rate', "rate: double", "not supported for float"),
            ('x = "%x" % rate', "rate: double", "not supported for float"),
            ('x = "%d" % None', "count: int", "not supported for None"),
            ('x = "%s" % raw', "raw: bytes", "not supported for type [B"),
        )
        for statement, params, expected in bad_cases:
            with self.subTest(statement=statement):
                with self.assertRaises(JasminCompilerError) as raised:
                    _ = _compiled_class(_host(statement, params))
                self.assertIn(expected, str(raised.exception))


class FormatSpecJvmRoundTripTests(unittest.TestCase):
    def test_jvm_round_trip_matches_cpython_and_root_locale(self) -> None:
        cache_dir = Path.home() / ".cache/py2apk"
        jasmin_jar = (
            next(cache_dir.rglob("jasmin*.jar"), None) if cache_dir.is_dir() else None
        )
        javac_bin = shutil.which("javac")
        java_bin = shutil.which("java")
        if jasmin_jar is None or javac_bin is None or java_bin is None:
            self.skipTest("jasmin or JDK not available")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            src = root / "src"
            classes = root / "classes"
            src.mkdir()
            classes.mkdir()

            _ = (src / "app.py").write_text(
                "\n".join(
                    (
                        "double = float",
                        "",
                        "class Box:",
                        "    label: str",
                        "    def __init__(self, label: str) -> None:",
                        "        self.label = label",
                        "",
                        "def fmt_ints(n: int) -> list[str]:",
                        "    return [",
                        '        f"{n:d}",',
                        '        f"{n:+d}",',
                        '        f"{n: d}",',
                        '        f"{n:06d}",',
                        '        f"{n:<6d}",',
                        '        f"{n:>6d}",',
                        '        f"{n:=06d}",',
                        '        f"{n:*^7d}",',
                        '        f"{n:,d}",',
                        '        f"{n:_d}",',
                        '        f"{n:06,d}",',
                        '        f"{n:b}",',
                        '        f"{n:#b}",',
                        '        f"{n:#010_b}",',
                        '        f"{n:o}",',
                        '        f"{n:#08o}",',
                        '        f"{n:x}",',
                        '        f"{n:#08x}",',
                        '        f"{n:#X}",',
                        '        f"{n:.2f}",',
                        "    ]",
                        "",
                        "def fmt_char_code(code: int) -> list[str]:",
                        '    return [f"{code:c}", f"{code:4c}", f"{code:*^5c}"]',
                        "",
                        "def fmt_bools(flag: bool) -> list[str]:",
                        '    return [f"{flag}", f"{flag:d}", f"{flag:5}", f"{flag:.2f}", f"{flag!s}", f"{flag!r}", f"{flag!a}"]',
                        "",
                        "def fmt_none() -> list[str]:",
                        '    return [f"{None}", f"{None!s:>6}", f"{None!r}", f"{None!a}"]',
                        "",
                        "def fmt_strs(s: str) -> list[str]:",
                        "    return [",
                        '        f"{s}",',
                        '        f"{s:s}",',
                        '        f"{s:6}",',
                        '        f"{s:>6}",',
                        '        f"{s:*^6}",',
                        '        f"{s:.2}",',
                        '        f"{s:5.2}",',
                        '        f"{s!s}",',
                        '        f"{s!r}",',
                        '        f"{s!a}",',
                        '        f"{s!r:>10}",',
                        "    ]",
                        "",
                        "def fmt_doubles(x: double) -> list[str]:",
                        "    return [",
                        '        f"{x:.2f}",',
                        '        f"{x:.2F}",',
                        '        f"{x:010.2f}",',
                        '        f"{x:+010.2f}",',
                        '        f"{x:e}",',
                        '        f"{x:E}",',
                        '        f"{x:g}",',
                        '        f"{x:#g}",',
                        '        f"{x:G}",',
                        '        f"{x:.1%}",',
                        '        f"{x:,.2f}",',
                        '        f"{x:_.2f}",',
                        '        f"{x:015,.2f}",',
                        '        f"{x:0}",',
                        "    ]",
                        "",
                        "def fmt_nested(n: int, x: double, s: str, w: int, p: int) -> list[str]:",
                        '    return [f"{n:{w}d}", f"{x:{w}.{p}f}", f"{s:{w}.{p}}"]',
                        "",
                        "def fmt_fields(label: str, items: list[int]) -> str:",
                        "    box = Box(label)",
                        '    return f"{box.label}:{items[0]:04d}"',
                        "",
                        "def fmt_percent(n: int, x: double, s: str, flag: bool) -> list[str]:",
                        "    return [",
                        '        "n=%04d" % n,',
                        '        "%.4d" % n,',
                        '        "%05.2d" % n,',
                        '        "%#08x" % n,',
                        '        "%#08o" % n,',
                        '        "%d %i %u" % (x, x, x),',
                        '        "%.2f %F %g %#g" % (x, x, x, x),',
                        '        "%s|%r|%a|%5s|%-5s|%.2s" % (s, s, s, s, s, s),',
                        '        "%s|%r|%d" % (flag, flag, flag),',
                        '        "%s|%r|%a" % (None, None, None),',
                        '        "%c|%5c|%-5c" % (65, "A", "A"),',
                        '        "100%%" % (),',
                        "    ]",
                        "",
                    )
                ),
                encoding="utf-8",
            )
            _ = (root / "AndroidManifest.xml").write_text(
                "<manifest />", encoding="utf-8"
            )
            _alias_catalog(root / "jars.db")
            self.assertEqual(compile_project(root), 0)

            out = root / ".py2apk" / "j"
            py2apk_j = ensure_stdlib_jasmin(root / "stdlib_j") / "py2apk.j"
            for j_path in [*sorted(out.rglob("*.j")), py2apk_j]:
                assembled = subprocess.run(  # noqa: S603
                    [
                        java_bin,
                        "-jar",
                        str(jasmin_jar),
                        "-d",
                        str(classes),
                        str(j_path),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(assembled.stderr, "", assembled.stderr)

            driver = root / "Driver.java"
            _ = driver.write_text(
                "\n".join(
                    (
                        "public class Driver {",
                        "    static void dump(String tag, String[] items) {",
                        "        for (int i = 0; i < items.length; i++) {",
                        "            System.out.println(tag + \"[\" + i + \"]=\" + items[i].replace(\"\\n\", \"<NL>\"));",
                        "        }",
                        "    }",
                        "    public static void main(String[] args) {",
                        "        dump(\"int42\", app.fmt_ints(42));",
                        "        dump(\"intm42\", app.fmt_ints(-42));",
                        "        dump(\"intmin\", app.fmt_ints(Integer.MIN_VALUE));",
                        "        dump(\"charA\", app.fmt_char_code(65));",
                        "        dump(\"charE\", app.fmt_char_code(0x1F600));",
                        "        dump(\"boolT\", app.fmt_bools(true));",
                        "        dump(\"boolF\", app.fmt_bools(false));",
                        "        dump(\"none\", app.fmt_none());",
                        "        dump(\"str1\", app.fmt_strs(\"a\\uD83D\\uDE00b\"));",
                        "        dump(\"str2\", app.fmt_strs(\"caf\\u00e9'\\t\\n\"));",
                        "        dump(\"dbl1\", app.fmt_doubles(1234.5));",
                        "        dump(\"dblm0\", app.fmt_doubles(-0.0));",
                        "        dump(\"dblinf\", app.fmt_doubles(Double.POSITIVE_INFINITY));",
                        "        dump(\"dblminf\", app.fmt_doubles(Double.NEGATIVE_INFINITY));",
                        "        dump(\"dblnan\", app.fmt_doubles(Double.NaN));",
                        "        dump(\"nested\", app.fmt_nested(42, 3.14159, \"a\\uD83D\\uDE00b\", 8, 2));",
                        "        int[] nums = new int[] {7};",
                        "        System.out.println(\"fields=\" + app.fmt_fields(\"hi\", nums));",
                        "        dump(\"pct\", app.fmt_percent(-3, -3.9, \"a\\uD83D\\uDE00b\", true));",
                        "        boolean threw = false;",
                        "        try {",
                        "            app.fmt_nested(42, 1.0, \"a\", -1, 2);",
                        "        } catch (IllegalArgumentException exc) {",
                        "            threw = true;",
                        "        }",
                        "        System.out.println(\"neg_width_threw=\" + threw);",
                        "    }",
                        "}",
                    )
                ),
                encoding="utf-8",
            )
            _ = subprocess.run(  # noqa: S603
                [javac_bin, "-cp", str(classes), str(driver), "-d", str(classes)],
                check=True,
                capture_output=True,
                text=True,
            )

            # Run under German locale (de_DE) to prove Locale.ROOT is enforced everywhere.
            run = subprocess.run(  # noqa: S603
                [
                    java_bin,
                    "-Xverify:all",
                    "-Duser.language=de",
                    "-Duser.country=DE",
                    "-cp",
                    str(classes),
                    "Driver",
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            actual_lines: dict[str, str] = {}
            for line in run.stdout.splitlines():
                key, value = line.split("=", 1)
                actual_lines[key] = value

            int_specs = (
                "d",
                "+d",
                " d",
                "06d",
                "<6d",
                ">6d",
                "=06d",
                "*^7d",
                ",d",
                "_d",
                "06,d",
                "b",
                "#b",
                "#010_b",
                "o",
                "#08o",
                "x",
                "#08x",
                "#X",
                ".2f",
            )
            for tag, num in (("int42", 42), ("intm42", -42), ("intmin", -2147483648)):
                for i, spec in enumerate(int_specs):
                    self.assertEqual(
                        actual_lines[f"{tag}[{i}]"],
                        _cpython_format(num, spec),
                        f"{tag}[{i}] spec={spec!r}",
                    )

            for tag, code in (("charA", 65), ("charE", 0x1F600)):
                for i, spec in enumerate(("c", "4c", "*^5c")):
                    self.assertEqual(
                        actual_lines[f"{tag}[{i}]"],
                        _cpython_format(code, spec),
                        f"{tag}[{i}]",
                    )

            for tag, flag in (("boolT", True), ("boolF", False)):
                expected = (
                    f"{flag}",
                    f"{flag:d}",
                    f"{flag:5}",
                    f"{flag:.2f}",
                    f"{flag!s}",
                    f"{flag!r}",
                    f"{flag!a}",
                )
                for i, exp in enumerate(expected):
                    self.assertEqual(actual_lines[f"{tag}[{i}]"], exp, f"{tag}[{i}]")

            for i, exp in enumerate(
                (f"{None}", f"{None!s:>6}", f"{None!r}", f"{None!a}")
            ):
                self.assertEqual(actual_lines[f"none[{i}]"], exp, f"none[{i}]")

            for tag, s in (("str1", "a\U0001f600b"), ("str2", "café'\t\n")):
                expected = (
                    f"{s}",
                    f"{s:s}",
                    f"{s:6}",
                    f"{s:>6}",
                    f"{s:*^6}",
                    f"{s:.2}",
                    f"{s:5.2}",
                    f"{s!s}",
                    f"{s!r}",
                    f"{s!a}",
                    f"{s!r:>10}",
                )
                for i, exp in enumerate(expected):
                    self.assertEqual(
                        actual_lines[f"{tag}[{i}]"],
                        exp.replace("\n", "<NL>"),
                        f"{tag}[{i}]",
                    )

            dbl_specs = (
                ".2f",
                ".2F",
                "010.2f",
                "+010.2f",
                "e",
                "E",
                "g",
                "#g",
                "G",
                ".1%",
                ",.2f",
                "_.2f",
                "015,.2f",
                "0",
            )
            for tag, val in (
                ("dbl1", 1234.5),
                ("dblm0", -0.0),
                ("dblinf", math.inf),
                ("dblminf", -math.inf),
                ("dblnan", math.nan),
            ):
                for i, spec in enumerate(dbl_specs):
                    self.assertEqual(
                        actual_lines[f"{tag}[{i}]"],
                        _cpython_format(val, spec),
                        f"{tag}[{i}] spec={spec!r}",
                    )

            emoji_str = "a\U0001f600b"
            for i, exp in enumerate(
                (f"{42:8d}", f"{3.14159:8.2f}", _cpython_format(emoji_str, "8.2"))
            ):
                self.assertEqual(actual_lines[f"nested[{i}]"], exp, f"nested[{i}]")

            self.assertEqual(actual_lines["fields"], "hi:0007")

            pct_expected = (
                _cpython_percent("n=%04d", -3),
                _cpython_percent("%.4d", -3),
                _cpython_percent("%05.2d", -3),
                _cpython_percent("%#08x", -3),
                _cpython_percent("%#08o", -3),
                _cpython_percent("%d %i %u", (-3.9, -3.9, -3.9)),
                _cpython_percent("%.2f %F %g %#g", (-3.9, -3.9, -3.9, -3.9)),
                _cpython_percent(
                    "%s|%r|%a|%5s|%-5s|%.2s",
                    (
                        "a\U0001f600b",
                        "a\U0001f600b",
                        "a\U0001f600b",
                        "a\U0001f600b",
                        "a\U0001f600b",
                        "a\U0001f600b",
                    ),
                ),
                _cpython_percent("%s|%r|%d", (True, True, True)),
                _cpython_percent("%s|%r|%a", (None, None, None)),
                _cpython_percent("%c|%5c|%-5c", (65, "A", "A")),
                _cpython_percent("100%%", ()),
            )
            for i, exp in enumerate(pct_expected):
                self.assertEqual(actual_lines[f"pct[{i}]"], exp, f"pct[{i}]")

            self.assertEqual(actual_lines["neg_width_threw"], "true")
