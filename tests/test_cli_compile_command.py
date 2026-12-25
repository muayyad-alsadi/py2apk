from __future__ import annotations

import contextlib
import io
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from _compile_helpers import FakeProgress, _alias_catalog

from Py2APK.cli_compile import compile_project
from Py2APK.jar_index import API_CLASS_MEMBER, API_SCHEMA
from Py2APK.stdlib_cache import write_stamp

_LENGTH_SOURCE = "\n".join(
    (
        "class Host:",
        "    def run(self, label: str) -> None:",
        "        size = label.length()",
        "",
    )
)

_FIELD_SOURCE = "\n".join(
    (
        "from demo import Feature",
        "",
        "class Host:",
        "    def run(self) -> int:",
        "        return Feature.FLAG",
        "",
    )
)

_CLASS_SOURCE = "\n".join(
    (
        "from demo import NewType",
        "",
        "class Host:",
        "    def run(self, value: NewType) -> None:",
        "        pass",
        "",
    )
)


def _api_project(
    root: Path, min_sdk: int | None, source: str = _LENGTH_SOURCE
) -> None:
    _ = (root / "AndroidManifest.xml").write_text("<manifest />")
    (root / "src" / "com" / "example").mkdir(parents=True)
    _ = (root / "src" / "com" / "example" / "Host.py").write_text(source)
    if min_sdk is not None:
        _ = (root / "apktool.yml").write_text(
            f"apkFileName: app.apk\nsdkInfo:\n  minSdkVersion: {min_sdk}\n"
        )
    database = root / "jars.db"
    _alias_catalog(database)
    connection = sqlite3.connect(database)
    _ = connection.executemany(
        "INSERT INTO classes (internal, super_internal, is_interface) VALUES (?, ?, ?)",
        (
            ("demo/Feature", "java/lang/Object", 0),
            ("demo/NewType", "java/lang/Object", 0),
        ),
    )
    _ = connection.execute(
        "INSERT INTO fields (owner, name, descriptor, is_static) VALUES (?, ?, ?, ?)",
        ("demo/Feature", "FLAG", "I", 1),
    )
    _ = connection.executescript(API_SCHEMA)
    _ = connection.executemany(
        "INSERT INTO api_levels (owner, member, since) VALUES (?, ?, ?)",
        (
            ("java/lang/String", "length()I", 26),
            ("demo/Feature", "FLAG", 26),
            ("demo/NewType", API_CLASS_MEMBER, 26),
        ),
    )
    connection.commit()
    connection.close()


def _run_compiler(root: Path, *, checked_int: bool = False) -> tuple[int, str, str]:
    output = io.StringIO()
    errors = io.StringIO()
    FakeProgress.descriptions = []
    FakeProgress.initial_descriptions = []
    with (
        mock.patch("Py2APK.cli_compile.tqdm", new=FakeProgress),
        contextlib.redirect_stdout(output),
        contextlib.redirect_stderr(errors),
    ):
        status = compile_project(root, checked_int=checked_int)
    return status, output.getvalue(), errors.getvalue()


def _compile_after_lowering_min_sdk(
    source: str,
) -> tuple[tuple[int, str], bool, tuple[int, str]]:
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        _api_project(root, min_sdk=26, source=source)
        first_status, _out, first_errors = _run_compiler(root)
        output_file = root / ".py2apk" / "j" / "com" / "example" / "Host.j"
        existed = output_file.is_file()
        config = root / "apktool.yml"
        _ = config.write_text(
            "apkFileName: app.apk\nsdkInfo:\n  minSdkVersion: 21\n"
        )
        stamp = output_file.stat().st_mtime_ns
        os.utime(config, ns=(stamp + 1_000_000_000, stamp + 1_000_000_000))
        os.utime(
            root / "src" / "com" / "example" / "Host.py",
            ns=(stamp - 1_000_000_000, stamp - 1_000_000_000),
        )
        second_status, _out, second_errors = _run_compiler(root)
    return (first_status, first_errors), existed, (second_status, second_errors)


class MinApiCompileTests(unittest.TestCase):
    def run_compiler(self, root: Path) -> tuple[int, str, str]:
        return _run_compiler(root)

    def test_rejects_an_invoke_newer_than_min_sdk(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            _api_project(root, min_sdk=21)

            status, _output, errors = self.run_compiler(root)

            self.assertEqual(status, 1)
            self.assertEqual(errors.count("error: "), 1)
            self.assertIn("java.lang.String.length requires API 26", errors)
            self.assertIn("minSdkVersion is 21", errors)
            self.assertIn("Host.py:3:", errors)

    def test_compiles_when_min_sdk_covers_the_api(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            _api_project(root, min_sdk=26)

            status, _output, errors = self.run_compiler(root)

            self.assertEqual(status, 0)
            self.assertEqual(errors, "")

    def test_project_without_apktool_yml_skips_the_check(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            _api_project(root, min_sdk=None)

            status, _output, errors = self.run_compiler(root)

            self.assertEqual(status, 0)
            self.assertEqual(errors, "")

    def test_lowering_min_sdk_recompiles_and_fails(self) -> None:
        cases = (
            ("invoke", _LENGTH_SOURCE, "requires API 26, minSdkVersion is 21"),
            (
                "field",
                _FIELD_SOURCE,
                "demo.Feature.FLAG requires API 26, minSdkVersion is 21",
            ),
        )
        for label, source, expected in cases:
            with self.subTest(label):
                first, existed, (status, errors) = _compile_after_lowering_min_sdk(
                    source
                )
                self.assertEqual(first, (0, ""))
                self.assertTrue(existed)
                self.assertEqual(status, 1)
                self.assertIn(expected, errors)


def _only_error(test: unittest.TestCase, source: str, min_sdk: int) -> str:
    """Return the one error line of a project that does not compile."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        _api_project(root, min_sdk=min_sdk, source=source)
        status, _output, errors = _run_compiler(root)
    test.assertEqual(status, 1)
    test.assertEqual(errors.count("error: "), 1)
    return errors


class MinApiFieldAndClassCompileTests(unittest.TestCase):
    def test_rejects_field_read_and_class_reference_newer_than_min_sdk(self) -> None:
        cases = (
            ("field", _FIELD_SOURCE, "Host.py:5:", "demo.Feature.FLAG requires API 26"),
            ("class", _CLASS_SOURCE, "Host.py:4:", "demo.NewType requires API 26"),
        )
        for label, source, location, detail in cases:
            with self.subTest(label):
                errors = _only_error(self, source, 21)
                self.assertIn(detail, errors)
                self.assertIn("minSdkVersion is 21", errors)
                self.assertIn(location, errors)


class CheckedIntCompileTests(unittest.TestCase):
    def test_the_option_compiles_the_project_again(self) -> None:
        source = "def f(a: int, b: int) -> int:\n    return (a * b & 255) + a\n"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _api_project(root, min_sdk=26, source=source)
            host = root / ".py2apk" / "j" / "com" / "example" / "Host.j"
            for checked, modified in ((False, 2), (True, 2), (True, 0), (False, 2)):
                with self.subTest(checked=checked, modified=modified):
                    status, output, errors = _run_compiler(root, checked_int=checked)
                    self.assertEqual(status, 0, errors)
                    self.assertIn(f"modified: {modified};", output)
                    text = host.read_text(encoding="utf-8")
                    self.assertEqual("Math/addExact(II)I" in text, checked)
                    self.assertIn("imul", text)


class SourceErrorCompileTests(unittest.TestCase):
    def test_names_the_file_and_the_line_of_the_user(self) -> None:
        late = "async def f() -> int:\n    return 1\nX: int = asyncio.run(f())\n"
        cases = (
            (
                "import",
                "import asyncio\n\nfrom collections import OrderedDict\n",
                "Host.py:3: unsupported import collections: ",
            ),
            (
                "default",
                "def f(x: long = 1.5) -> long:\n    return x\n",
                "Host.py:1: default for parameter 'x'",
            ),
            ("type", "\ndef f(x: Missing) -> None:\n    pass\n", "Host.py:2: "),
            ("syntax", "def f() -> None:\n    x = = 1\n", "Host.py:2: invalid"),
            ("late", f"import asyncio\n{late}", "Host.py:4: asyncio.run at module"),
        )
        for label, source, expected in cases:
            with self.subTest(label):
                errors = _only_error(self, source, 26)
                self.assertEqual(len(errors.splitlines()), 1, errors)
                self.assertTrue(errors.startswith("error: "), errors)
                self.assertIn(expected, errors)


class CompileCommandTests(unittest.TestCase):
    def make_project(self, root: Path) -> tuple[Path, Path]:
        _ = (root / "AndroidManifest.xml").write_text("<manifest />")
        source_root = root / "src"
        source_root.mkdir()
        return source_root, root / ".py2apk"

    def run_compiler(self, root: Path) -> tuple[int, str, str]:
        output = io.StringIO()
        errors = io.StringIO()
        FakeProgress.descriptions = []
        FakeProgress.initial_descriptions = []
        with (
            mock.patch("Py2APK.cli_compile.tqdm", new=FakeProgress),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(errors),
        ):
            status = compile_project(root)
        return status, output.getvalue(), errors.getvalue()

    def test_rejects_a_missing_project_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            status, output, errors = self.run_compiler(root)

            self.assertEqual(status, 1)
            self.assertEqual(output, "")
            self.assertIn("./AndroidManifest.xml", errors)
            self.assertIn("./src", errors)
            self.assertNotIn("./target", errors)

    def test_creates_jasmin_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            _ = self.make_project(root)

            status, output, errors = self.run_compiler(root)

            self.assertEqual(status, 0)
            self.assertEqual(errors, "")
            self.assertTrue((root / ".py2apk/j").is_dir())
            self.assertIn("scanned: 0; modified: 0; compiled: 0", output)

    def test_compiles_missing_and_older_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source_root, target_root = self.make_project(root)
            package = source_root / "com/example/app"
            package.mkdir(parents=True)

            changed = package / "Changed.py"
            equal = package / "Equal.py"
            older = package / "Older.py"
            missing = package / "Missing.py"
            for source in (changed, equal, older, missing):
                _ = source.write_text(f"class {source.stem}:\n    pass\n")

            jasmin_package = target_root / "j/com/example/app"
            jasmin_package.mkdir(parents=True)
            changed_output = jasmin_package / "Changed.j"
            equal_output = jasmin_package / "Equal.j"
            older_output = jasmin_package / "Older.j"
            _ = changed_output.write_text("; old\n")
            _ = equal_output.write_text("; current\n")
            _ = older_output.write_text("; current\n")
            write_stamp(target_root / "j")
            _ = (root / "jars.db").write_bytes(b"")

            old_time = 1_700_000_000_000_000_000
            new_time = old_time + 1_000_000_000
            os.utime(changed_output, ns=(old_time, old_time))
            os.utime(changed, ns=(new_time, new_time))
            os.utime(equal_output, ns=(new_time, new_time))
            os.utime(equal, ns=(new_time, new_time))
            os.utime(older_output, ns=(new_time, new_time))
            os.utime(older, ns=(old_time, old_time))

            status, output, errors = self.run_compiler(root)

            self.assertEqual(status, 0)
            self.assertEqual(errors, "")
            self.assertIn("scanned: 4; modified: 2; compiled: 2", output)
            self.assertIn("Scanning sources", FakeProgress.initial_descriptions)
            self.assertIn("./src/com/example/app/Changed.py", FakeProgress.descriptions)
            self.assertIn("./src/com/example/app/Missing.py", FakeProgress.descriptions)
            self.assertNotIn(
                "./src/com/example/app/Equal.py", FakeProgress.descriptions
            )
            self.assertNotIn(
                "./src/com/example/app/Older.py", FakeProgress.descriptions
            )
            self.assertIn(
                ".class public com/example/app/Changed", changed_output.read_text()
            )
            self.assertTrue((jasmin_package / "Missing.j").is_file())
            self.assertEqual(equal_output.read_text(), "; current\n")
            self.assertEqual(older_output.read_text(), "; current\n")

    def test_new_compiler_compiles_each_source_again(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _api_project(root, None)
            for stamp, count in (("a", 2), ("a", 0), ("b", 2), ("b", 0)):
                output = io.StringIO()
                with (
                    self.subTest(stamp=stamp, count=count),
                    mock.patch("Py2APK.cli_compile.ensure_stdlib_jasmin"),
                    mock.patch(
                        "Py2APK.stdlib_cache.compiler_stamp", return_value=stamp
                    ),
                    contextlib.redirect_stdout(output),
                    contextlib.redirect_stderr(io.StringIO()),
                ):
                    self.assertEqual(compile_project(root), 0)
                    self.assertIn(f"compiled: {count}", output.getvalue())

    def test_incremental_compile_invalidates_callers_on_signature_change(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            src = root / "src"
            src.mkdir()
            _ = (root / "AndroidManifest.xml").write_text(
                "<manifest />", encoding="utf-8"
            )
            _alias_catalog(root / "jars.db")
            callee = src / "Callee.py"
            caller = src / "Caller.py"
            _ = callee.write_text(
                "def add(a: int, b: int = 1) -> int:\n    return a + b\n",
                encoding="utf-8",
            )
            _ = caller.write_text(
                "from Callee import add\n\ndef run() -> int:\n    return add(5)\n",
                encoding="utf-8",
            )
            status, _out, err = self.run_compiler(root)
            self.assertEqual(status, 0, err)
            caller_j = root / ".py2apk" / "j" / "Caller.j"
            self.assertIn("iconst_1", caller_j.read_text(encoding="utf-8"))

            os.utime(caller, (1_700_000_000, 1_700_000_000))
            _ = callee.write_text(
                "def add(a: int, b: int = 2) -> int:\n    return a + b\n",
                encoding="utf-8",
            )
            os.utime(callee, (1_800_000_000, 1_800_000_000))
            status, out, err = self.run_compiler(root)
            self.assertEqual(status, 0, err)
            self.assertIn("compiled: 2", out)
            self.assertIn("iconst_2", caller_j.read_text(encoding="utf-8"))
