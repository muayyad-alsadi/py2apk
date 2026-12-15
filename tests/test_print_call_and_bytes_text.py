from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from _compile_helpers import (
    _alias_catalog,
    _compiled_class,
)

from Py2APK.cli_compile import compile_project
from Py2APK.compiler_j import JasminCompilerError


def _class_source(body: str, params: str = "", return_type: str = "None") -> str:
    indented = "\n".join(f"        {line}" for line in body.splitlines())
    signature = f"self, {params}" if params else "self"
    return f"class Host:\n    def run({signature}) -> {return_type}:\n{indented}\n"


def _expect_compile_error(
    test: unittest.TestCase, source: str, expected: str
) -> None:
    with test.assertRaises(JasminCompilerError) as caught:
        _ = _compiled_class(source)
    test.assertIn(expected, str(caught.exception))


class BytesDecodeAliasTests(unittest.TestCase):
    def test_utf8_encoding_aliases_lower_to_utf8_decoder(self) -> None:
        cases: tuple[tuple[str, str, str], ...] = (
            ("upper_hyphen", 'text = data.decode("UTF-8")', "REPORT"),
            ("mixed_hyphen", 'text = data.decode("Utf-8")', "REPORT"),
            ("lower_compact", 'text = data.decode("utf8")', "REPORT"),
            ("upper_compact", 'text = data.decode("UTF8")', "REPORT"),
            ("lower_underscore", 'text = data.decode("utf_8")', "REPORT"),
            ("upper_underscore", 'text = data.decode("UTF_8")', "REPORT"),
            (
                "kw_alias_replace",
                'text = data.decode(encoding="UTF8", errors="replace")',
                "REPLACE",
            ),
            (
                "pos_alias_strict",
                'text = data.decode("utf_8", "strict")',
                "REPORT",
            ),
        )
        for label, line, action in cases:
            with self.subTest(case=label):
                jasmin = _compiled_class(_class_source(line, params="data: bytes"))
                self.assertIn('ldc "UTF-8"', jasmin)
                self.assertIn(
                    "invokestatic java/nio/charset/Charset/forName"
                    "(Ljava/lang/String;)Ljava/nio/charset/Charset;",
                    jasmin,
                )
                self.assertIn(
                    f"getstatic java/nio/charset/CodingErrorAction/{action} "
                    "Ljava/nio/charset/CodingErrorAction;",
                    jasmin,
                )
                self.assertIn(
                    "invokevirtual java/nio/CharBuffer/toString()Ljava/lang/String;",
                    jasmin,
                )

    def test_non_utf8_and_ignore_remain_rejected(self) -> None:
        cases: tuple[tuple[str, str, str], ...] = (
            (
                "latin1",
                _class_source('text = data.decode("latin-1")', params="data: bytes"),
                "bytes.decode only supports 'utf-8'",
            ),
            (
                "utf16",
                _class_source('text = data.decode("utf-16")', params="data: bytes"),
                "bytes.decode only supports 'utf-8'",
            ),
            (
                "utf8_sig",
                _class_source('text = data.decode("utf-8-sig")', params="data: bytes"),
                "bytes.decode only supports 'utf-8'",
            ),
            (
                "dynamic",
                _class_source("text = data.decode(enc)", params="data: bytes, enc: str"),
                "bytes.decode only supports 'utf-8'",
            ),
            (
                "ignore",
                _class_source(
                    'text = data.decode("UTF-8", errors="ignore")', params="data: bytes"
                ),
                "bytes.decode errors must be 'strict' or 'replace'",
            ),
        )
        for label, source, expected in cases:
            with self.subTest(case=label):
                _expect_compile_error(self, source, expected)


class PrintCallTests(unittest.TestCase):
    def test_print_forms_lower_to_print_stream(self) -> None:
        sys_out = "getstatic java/lang/System/out Ljava/io/PrintStream;"
        cases: tuple[tuple[str, str, tuple[str, ...]], ...] = (
            (
                "zero_args",
                _class_source("print()"),
                (sys_out, "invokevirtual java/io/PrintStream/println()V"),
            ),
            (
                "str_arg",
                _class_source("print(text)", params="text: str"),
                (
                    sys_out,
                    "invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V",
                ),
            ),
            (
                "int_arg",
                _class_source("print(count)", params="count: int"),
                (sys_out, "invokevirtual java/io/PrintStream/println(I)V"),
            ),
            (
                "bool_arg",
                _class_source("print(flag)", params="flag: bool"),
                (sys_out, "invokevirtual java/io/PrintStream/println(Z)V"),
            ),
            (
                "float_arg",
                _class_source("print(ratio)", params="ratio: float"),
                (sys_out, "invokevirtual java/io/PrintStream/println(F)V"),
            ),
            (
                "double_arg",
                _class_source("print(wide)", params="wide: double"),
                (sys_out, "invokevirtual java/io/PrintStream/println(D)V"),
            ),
            (
                "none_arg",
                _class_source("print(None)"),
                (
                    sys_out,
                    "aconst_null",
                    "invokevirtual java/io/PrintStream/println(Ljava/lang/Object;)V",
                ),
            ),
            (
                "object_arg",
                _class_source("print(self)"),
                (
                    sys_out,
                    "invokevirtual java/io/PrintStream/println(Ljava/lang/Object;)V",
                ),
            ),
            (
                "multi_arg",
                _class_source(
                    'print("n:", count, text)', params="count: int, text: str"
                ),
                (
                    'ldc " "',
                    "invokevirtual java/io/PrintStream/print(Ljava/lang/String;)V",
                    "invokevirtual java/io/PrintStream/print(I)V",
                    "invokevirtual java/io/PrintStream/println(Ljava/lang/String;)V",
                ),
            ),
        )
        for label, source, snippets in cases:
            with self.subTest(case=label):
                jasmin = _compiled_class(source)
                for snippet in snippets:
                    self.assertIn(snippet, jasmin)
                self.assertNotIn("\n    pop\n", jasmin)


    def test_print_rejects_unsupported_forms(self) -> None:
        cases: tuple[tuple[str, str, str], ...] = (
            (
                "sep_kw",
                _class_source('print("a", sep=",")'),
                "keyword arguments are unsupported",
            ),
            (
                "end_kw",
                _class_source('print("a", end="")'),
                "keyword arguments are unsupported",
            ),
            (
                "file_kw",
                _class_source('print("a", file=None)'),
                "keyword arguments are unsupported",
            ),
            (
                "flush_kw",
                _class_source('print("a", flush=True)'),
                "keyword arguments are unsupported",
            ),
            (
                "nested_kw",
                _class_source('print(print("a", sep=","))'),
                "keyword arguments are unsupported",
            ),
            (
                "bytes_arg",
                _class_source("print(data)", params="data: bytes"),
                "unsupported builtin print",
            ),
            (
                "array_arg",
                _class_source('print(["a", "b"])'),
                "unsupported builtin print",
            ),
            (
                "nested_void",
                _class_source('print(print("a"))'),
                "unsupported builtin print",
            ),
            (
                "return_void_from_int",
                _class_source('return print("a")', return_type="int"),
                "return type V does not match I",
            ),
        )
        for label, source, expected in cases:
            with self.subTest(case=label):
                _expect_compile_error(self, source, expected)

    def test_jvm_print_and_utf8_aliases(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        py_source = "\n".join(
            (
                "def emit_all() -> None:",
                "    print()",
                '    print("hi")',
                "    print(42)",
                "    print(True)",
                "    print(1.5)",
                "    print(None)",
                '    print("n:", 7, "ok")',
                "",
                "def decode_aliases(data: bytes, bad: bytes) -> str:",
                '    a = data.decode("UTF-8")',
                '    b = data.decode("utf8")',
                '    c = bad.decode("utf_8", errors="replace")',
                '    return f"{a}|{b}|{c}"',
                "",
            )
        )
        java_driver = "\n".join(
            (
                "public class Driver {",
                "    public static void main(String[] args) {",
                "        demo.emit_all();",
                "        byte[] ok = new byte[] {99, 97, 102, (byte) 0xc3, (byte) 0xa9};",
                "        byte[] bad = new byte[] {97, (byte) 0xff, 98};",
                "        String decoded = demo.decode_aliases(ok, bad);",
                '        if (!decoded.equals("caf\\u00e9|caf\\u00e9|a\\ufffdb")) {',
                "            throw new AssertionError(decoded);",
                "        }",
                '        System.out.println("JVM_PRINT_BYTES_OK");',
                "    }",
                "}",
            )
        )
        lines = _assemble_and_run_driver(self, tools, py_source, java_driver)
        self.assertEqual(
            lines,
            ["", "hi", "42", "true", "1.5", "null", "n: 7 ok", "JVM_PRINT_BYTES_OK"],
        )


def _find_jvm_tools() -> tuple[Path, str, str] | None:
    cache_root = Path.home() / ".cache/py2apk"
    jasmin_jar = (
        next(cache_root.rglob("jasmin*.jar"), None) if cache_root.is_dir() else None
    )
    javac_bin = shutil.which("javac")
    java_bin = shutil.which("java")
    if jasmin_jar is None or javac_bin is None or java_bin is None:
        return None
    return jasmin_jar, javac_bin, java_bin


def _assemble_and_run_driver(
    test: unittest.TestCase,
    tools: tuple[Path, str, str],
    py_source: str,
    java_driver: str,
) -> list[str]:
    jasmin_jar, javac_bin, java_bin = tools
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        (root / "src").mkdir()
        classes = root / "classes"
        classes.mkdir()
        _ = (root / "src" / "demo.py").write_text(py_source, encoding="utf-8")
        _ = (root / "AndroidManifest.xml").write_text("<manifest />", encoding="utf-8")
        _alias_catalog(root / "jars.db")
        test.assertEqual(compile_project(root), 0)
        for j_path in sorted((root / ".py2apk" / "j").rglob("*.j")):
            assembled = subprocess.run(  # noqa: S603
                [java_bin, "-jar", str(jasmin_jar), "-d", str(classes), str(j_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            test.assertEqual(assembled.stderr, "", assembled.stderr)
        driver = root / "Driver.java"
        _ = driver.write_text(java_driver, encoding="utf-8")
        subprocess.run(  # noqa: S603
            [javac_bin, "-cp", str(classes), str(driver), "-d", str(classes)],
            check=True,
        )
        run = subprocess.run(  # noqa: S603
            [java_bin, "-Xverify:all", "-cp", str(classes), "Driver"],
            check=True,
            capture_output=True,
            text=True,
        )
        return run.stdout.splitlines()
