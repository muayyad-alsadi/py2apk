from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from _compile_helpers import _alias_catalog, _compiled_class

from Py2APK.compiler_j import JasminCompilerError, compile_py2j
from Py2APK.jar_index import JarCatalog


def _class_source(body: str, *, params: str = "data: bytes", ret: str = "bytes") -> str:
    indented = "\n".join(
        f"        {line}" if line else "" for line in body.splitlines()
    )
    signature = f"self, {params}" if params else "self"
    return "\n".join(
        (
            "class Host:",
            f"    def run({signature}) -> {ret}:",
            indented,
            "",
        )
    )


class ByteSliceTests(unittest.TestCase):
    def test_lowers_step_one_bytes_slices(self) -> None:
        cases = (
            ("prefix", "return data[:3]"),
            ("range", "return data[1:3]"),
            ("full_copy", "return data[:]"),
            ("negative_bounds", "return data[-2:]"),
        )
        for name, body in cases:
            with self.subTest(case=name):
                jasmin = _compiled_class(_class_source(body))
                self.assertIn("invokestatic py2apk/slice_start(IIII)I", jasmin)
                self.assertIn("invokestatic py2apk/slice_stop(IIII)I", jasmin)
                self.assertIn(
                    "invokestatic java/util/Arrays/copyOfRange([BII)[B",
                    jasmin,
                )
                self.assertIn("newarray byte", jasmin)
                self.assertIn("areturn", jasmin)

    def test_lowers_strided_and_reversed_bytes_slices(self) -> None:
        cases = (
            ("strided", "return data[::2]", "data: bytes"),
            ("reversed", "return data[::-1]", "data: bytes"),
            ("dynamic_step", "return data[::step]", "data: bytes, step: int"),
        )
        for name, body, params in cases:
            with self.subTest(case=name):
                jasmin = _compiled_class(_class_source(body, params=params))
                self.assertIn("newarray byte", jasmin)
                self.assertIn("baload", jasmin)
                self.assertIn("bastore", jasmin)
                self.assertNotIn("copyOfRange", jasmin)
                lines = [line.strip() for line in jasmin.splitlines()]
                baload_index = lines.index("baload")
                self.assertTrue(
                    lines[baload_index + 1].startswith("istore"),
                    f"expected istore after baload, got: {lines[baload_index + 1]}",
                )
                bastore_index = lines.index("bastore")
                self.assertTrue(
                    lines[bastore_index - 1].startswith("iload"),
                    f"expected iload before bastore, got: {lines[bastore_index - 1]}",
                )

    def test_lowers_bytes_slice_chained_with_decode(self) -> None:
        jasmin = _compiled_class(
            _class_source(
                'return data[:300].decode("utf-8", errors="replace")',
                ret="str",
            )
        )
        self.assertIn(
            "invokestatic java/util/Arrays/copyOfRange([BII)[B",
            jasmin,
        )
        self.assertIn(
            "invokestatic java/nio/ByteBuffer/wrap([B)Ljava/nio/ByteBuffer;",
            jasmin,
        )
        self.assertIn(
            "getstatic java/nio/charset/CodingErrorAction/REPLACE "
            "Ljava/nio/charset/CodingErrorAction;",
            jasmin,
        )
        self.assertIn(
            "invokevirtual java/nio/CharBuffer/toString()Ljava/lang/String;",
            jasmin,
        )

    def test_rejects_unsupported_bytes_slice_operations(self) -> None:
        cases = (
            (
                "slice_assign",
                _class_source('data[:1] = b"a"', ret="None"),
                "a slice is only supported as a for iterable",
            ),
            (
                "zero_step",
                _class_source("return data[::0]"),
                "slice step cannot be zero",
            ),
            (
                "non_int_bound",
                _class_source('return data["a":]'),
                "slice bound must be int",
            ),
            (
                "for_over_slice",
                _class_source("for b in data[:1]:\n    pass", ret="None"),
                "for over bytes is unsupported",
            ),
        )
        for name, source, expected in cases:
            with self.subTest(case=name):
                with self.assertRaises(JasminCompilerError) as raised:
                    _compiled_class(source)
                self.assertIn(expected, str(raised.exception))

    def test_jvm_round_trip_bytes_slice(self) -> None:
        cache_root = Path.home() / ".cache/py2apk"
        jasmin_jar = (
            next(cache_root.rglob("jasmin*.jar"), None) if cache_root.is_dir() else None
        )
        javac_bin = shutil.which("javac")
        java_bin = shutil.which("java")
        if jasmin_jar is None or javac_bin is None or java_bin is None:
            self.skipTest("jasmin or JDK not available")

        source_text = "\n".join(
            (
                "class ByteSliceOps:",
                "    def prefix(self, data: bytes) -> bytes:",
                "        return data[:300]",
                "",
                "    def mid(self, data: bytes) -> bytes:",
                "        return data[1:3]",
                "",
                "    def full_copy(self, data: bytes) -> bytes:",
                "        return data[:]",
                "",
                "    def tail(self, data: bytes) -> bytes:",
                "        return data[-2:]",
                "",
                "    def empty_rev_bounds(self, data: bytes) -> bytes:",
                "        return data[5:2]",
                "",
                "    def empty_lit(self) -> bytes:",
                '        return b""[:3]',
                "",
                "    def stride(self, data: bytes) -> bytes:",
                "        return data[::2]",
                "",
                "    def reverse(self, data: bytes) -> bytes:",
                "        return data[::-1]",
                "",
                "    def dynamic_step(self, data: bytes, step: int) -> bytes:",
                "        return data[::step]",
                "",
                "    def high_byte_rev_at(self, data: bytes, idx: int) -> int:",
                "        part: bytes = data[::-1]",
                "        return part[idx]",
                "",
                "    def high_byte_copy_at(self, data: bytes, idx: int) -> int:",
                "        part: bytes = data[1:3]",
                "        return part[idx]",
                "",
                "    def decode_prefix(self, data: bytes) -> str:",
                '        return data[:300].decode("utf-8", errors="replace")',
                "",
            )
        )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            src = root / "src"
            j_dir = root / "j"
            classes = root / "classes"
            src.mkdir()
            j_dir.mkdir()
            classes.mkdir()
            database = root / "jars.db"
            _alias_catalog(database)

            ops_py = src / "ByteSliceOps.py"
            _ = ops_py.write_text(source_text, encoding="utf-8")
            catalog = JarCatalog(database)
            try:
                compile_py2j(ops_py, j_dir / "ByteSliceOps.j", catalog, {})
                compile_py2j(
                    Path("Py2APK/stdlib/py2apk.py"),
                    j_dir / "py2apk.j",
                    catalog,
                    {},
                )
            finally:
                catalog.close()

            for j_path in sorted(j_dir.rglob("*.j")):
                assembled = subprocess.run(  # noqa: S603
                    [java_bin, "-jar", str(jasmin_jar), "-d", str(classes), str(j_path)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(assembled.stderr, "", assembled.stderr)

            driver = root / "Driver.java"
            _ = driver.write_text(
                "\n".join(
                    (
                        "import java.util.Arrays;",
                        "public class Driver {",
                        "    private static void check(byte[] actual, byte[] expected, String label) {",
                        '        if (!Arrays.equals(actual, expected)) throw new AssertionError(label + ": " + Arrays.toString(actual));',
                        "    }",
                        "    public static void main(String[] args) {",
                        "        ByteSliceOps ops = new ByteSliceOps();",
                        "        byte[] four = new byte[]{10, 20, 30, 40};",
                        "        byte[] five = new byte[]{10, 20, 30, 40, 50};",
                        "        byte[] clamped = ops.prefix(four);",
                        '        check(clamped, four, "prefix");',
                        '        if (clamped == four) throw new AssertionError("prefix must copy");',
                        '        check(ops.mid(four), new byte[]{20, 30}, "mid");',
                        "        byte[] copy = ops.full_copy(four);",
                        '        check(copy, four, "full_copy");',
                        '        if (copy == four) throw new AssertionError("full_copy must copy");',
                        '        check(ops.tail(four), new byte[]{30, 40}, "tail");',
                        '        check(ops.empty_rev_bounds(four), new byte[0], "empty_rev_bounds");',
                        '        check(ops.empty_lit(), new byte[0], "empty_lit");',
                        '        check(ops.stride(five), new byte[]{10, 30, 50}, "stride");',
                        '        check(ops.reverse(four), new byte[]{40, 30, 20, 10}, "reverse");',
                        "        byte[] high = new byte[]{(byte) 0x80, (byte) 0xff, 0x01, (byte) 0xfe};",
                        '        check(ops.reverse(high), new byte[]{(byte) 0xfe, 0x01, (byte) 0xff, (byte) 0x80}, "high_rev");',
                        '        if (ops.high_byte_rev_at(high, 0) != 0xfe) throw new AssertionError("rev_at_0");',
                        '        if (ops.high_byte_rev_at(high, 2) != 0xff) throw new AssertionError("rev_at_2");',
                        '        if (ops.high_byte_rev_at(high, 3) != 0x80) throw new AssertionError("rev_at_3");',
                        '        if (ops.high_byte_copy_at(high, 0) != 0xff) throw new AssertionError("copy_at_0");',
                        '        if (ops.high_byte_copy_at(high, 1) != 0x01) throw new AssertionError("copy_at_1");',
                        "        boolean threw = false;",
                        "        try {",
                        "            ops.dynamic_step(four, 0);",
                        "        } catch (IllegalArgumentException e) {",
                        "            threw = true;",
                        "        }",
                        '        if (!threw) throw new AssertionError("expected IllegalArgumentException");',
                        "        byte[] utf8 = new byte[]{'h', 'i', (byte) 0xff, '!'};",
                        "        String decoded = ops.decode_prefix(utf8);",
                        '        if (!decoded.equals("hi\\ufffd!")) throw new AssertionError(decoded);',
                        '        System.out.println("JVM_BYTE_SLICE_OK");',
                        "    }",
                        "}",
                    )
                ),
                encoding="utf-8",
            )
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
            self.assertEqual(run.stdout.strip(), "JVM_BYTE_SLICE_OK")
