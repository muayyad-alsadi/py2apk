from __future__ import annotations

import gzip as py_gzip
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from _compile_helpers import _alias_catalog, _compiled_with_stdlib

from Py2APK.cli_compile import compile_project
from Py2APK.compiler_j import JasminCompilerError
from Py2APK.stdlib_cache import ensure_stdlib_jasmin


class GzipDecompressTests(unittest.TestCase):
    def test_compile_import_and_from_import(self) -> None:
        cases = (
            (
                "import_gzip",
                "\n".join(
                    (
                        "import gzip",
                        "",
                        "def roundtrip(raw: bytes) -> bytes:",
                        "    return gzip.decompress(gzip.compress(raw))",
                        "",
                    )
                ),
            ),
            (
                "from_gzip_import",
                "\n".join(
                    (
                        "from gzip import compress, decompress",
                        "",
                        "def roundtrip(raw: bytes) -> bytes:",
                        "    return decompress(compress(raw))",
                        "",
                    )
                ),
            ),
        )
        for label, source in cases:
            with self.subTest(label=label):
                jasmin = _compiled_with_stdlib(source)
                self.assertIn("invokestatic gzip/compress([B)[B", jasmin)
                self.assertIn("invokestatic gzip/decompress([B)[B", jasmin)

    def test_cached_gzip_jasmin_emits_streams_and_close(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / "stdlib_j"
            _ = ensure_stdlib_jasmin(cache=cache)
            gzip_j = (cache / "gzip.j").read_text(encoding="utf-8")
            self.assertIn("java/util/zip/GZIPInputStream", gzip_j)
            self.assertIn("java/util/zip/GZIPOutputStream", gzip_j)
            self.assertIn("java/io/ByteArrayInputStream", gzip_j)
            self.assertIn("java/io/ByteArrayOutputStream", gzip_j)
            self.assertIn("close()V", gzip_j)

    def test_rejections(self) -> None:
        cases = (
            (
                "decompress_str_arg",
                "import gzip\n\ndef bad() -> bytes:\n    return gzip.decompress('abc')\n",
            ),
            (
                "compress_str_arg",
                "import gzip\n\ndef bad() -> bytes:\n    return gzip.compress('abc')\n",
            ),
            (
                "from_import_str_arg",
                "from gzip import decompress\n\ndef bad() -> bytes:\n    return decompress('abc')\n",
            ),
            (
                "decompress_zero_args",
                "import gzip\n\ndef bad() -> bytes:\n    return gzip.decompress()\n",
            ),
            (
                "compress_zero_args",
                "import gzip\n\ndef bad() -> bytes:\n    return gzip.compress()\n",
            ),
            (
                "decompress_two_args",
                "import gzip\n\ndef bad(raw: bytes) -> bytes:\n    return gzip.decompress(raw, raw)\n",
            ),
            (
                "compress_two_args",
                "import gzip\n\ndef bad(raw: bytes) -> bytes:\n    return gzip.compress(raw, 9)\n",
            ),
            (
                "unsupported_open",
                "import gzip\n\ndef bad() -> None:\n    gzip.open('x')\n",
            ),
            (
                "unsupported_gzipfile",
                "import gzip\n\ndef bad() -> None:\n    gzip.GzipFile('x')\n",
            ),
        )
        for label, source in cases:
            with self.subTest(label=label), self.assertRaises(JasminCompilerError):
                _ = _compiled_with_stdlib(source)

    def test_jvm_round_trip_and_invalid_inputs(self) -> None:
        cache_root = Path.home() / ".cache/py2apk"
        jasmin_jar = (
            next(cache_root.rglob("jasmin*.jar"), None) if cache_root.is_dir() else None
        )
        javac_bin = shutil.which("javac")
        java_bin = shutil.which("java")
        if jasmin_jar is None or javac_bin is None or java_bin is None:
            self.skipTest("jasmin or JDK not available")

        payloads = (
            ("empty", b""),
            ("ascii", b"hello gzip from py2apk"),
            ("utf8", "مرحبا 世界 café".encode()),
            ("binary_large", bytes(range(256)) * 20),
        )
        sample_gz = py_gzip.compress(b"valid payload for corruption tests")
        invalid_inputs = (
            ("empty_bytes", b""),
            ("corrupt_header", b"not a gzip stream"),
            ("truncated", sample_gz[: len(sample_gz) // 2]),
            ("bad_trailer", sample_gz[:-1] + bytes([sample_gz[-1] ^ 0xFF])),
        )

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            src = root / "src"
            classes = root / "classes"
            data_dir = root / "data"
            src.mkdir()
            classes.mkdir()
            data_dir.mkdir()

            _ = (src / "app.py").write_text(
                "\n".join(
                    (
                        "import gzip",
                        "",
                        "def unpack(blob: bytes) -> bytes:",
                        "    return gzip.decompress(blob)",
                        "",
                        "def pack(raw: bytes) -> bytes:",
                        "    return gzip.compress(raw)",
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
            for j_path in sorted(out.rglob("*.j")):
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

            valid_names: list[str] = []
            for name, raw in payloads:
                _ = (data_dir / f"{name}.raw").write_bytes(raw)
                _ = (data_dir / f"{name}.gz").write_bytes(py_gzip.compress(raw))
                valid_names.append(name)

            invalid_names: list[str] = []
            for name, blob in invalid_inputs:
                _ = (data_dir / f"{name}.bad").write_bytes(blob)
                invalid_names.append(name)

            driver = root / "Driver.java"
            _ = driver.write_text(
                "\n".join(
                    (
                        "import java.io.IOException;",
                        "import java.nio.file.Files;",
                        "import java.nio.file.Path;",
                        "import java.nio.file.Paths;",
                        "import java.util.Arrays;",
                        "",
                        "public class Driver {",
                        "    public static void main(String[] args) throws Exception {",
                        "        Path dir = Paths.get(args[0]);",
                        "        String[] valid = args[1].split(\",\");",
                        "        for (String name : valid) {",
                        "            byte[] expected = Files.readAllBytes(dir.resolve(name + \".raw\"));",
                        "            byte[] pyGz = Files.readAllBytes(dir.resolve(name + \".gz\"));",
                        "            byte[] unpacked = app.unpack(pyGz);",
                        "            if (!Arrays.equals(expected, unpacked)) {",
                        "                throw new AssertionError(\"decompress mismatch: \" + name);",
                        "            }",
                        "            byte[] jvmGz = app.pack(expected);",
                        "            Files.write(dir.resolve(name + \".jvm.gz\"), jvmGz);",
                        "            byte[] round = app.unpack(jvmGz);",
                        "            if (!Arrays.equals(expected, round)) {",
                        "                throw new AssertionError(\"roundtrip mismatch: \" + name);",
                        "            }",
                        "        }",
                        "        String[] invalid = args[2].split(\",\");",
                        "        for (String name : invalid) {",
                        "            byte[] bad = Files.readAllBytes(dir.resolve(name + \".bad\"));",
                        "            boolean threw = false;",
                        "            try {",
                        "                app.unpack(bad);",
                        "            } catch (Throwable exc) {",
                        "                if (!(exc instanceof IOException)) {",
                        "                    throw new AssertionError(\"expected IOException: \" + name + \" got \" + exc);",
                        "                }",
                        "                threw = true;",
                        "            }",
                        "            if (!threw) {",
                        "                throw new AssertionError(\"expected IOException: \" + name);",
                        "            }",
                        "        }",
                        "        System.out.println(\"JVM_GZIP_OK\");",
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
                [
                    java_bin,
                    "-Xverify:all",
                    "-cp",
                    str(classes),
                    "Driver",
                    str(data_dir),
                    ",".join(valid_names),
                    ",".join(invalid_names),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(run.stdout.strip(), "JVM_GZIP_OK")

            for name, raw in payloads:
                with self.subTest(cpython_unpack=name):
                    jvm_gz = (data_dir / f"{name}.jvm.gz").read_bytes()
                    self.assertEqual(py_gzip.decompress(jvm_gz), raw)
