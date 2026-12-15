from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _compile_helpers import _alias_catalog, _compiled_with_stdlib

from Py2APK.cli_compile import compile_project
from Py2APK.compiler_j import JasminCompilerError, compile_py2j, index_project_types
from Py2APK.jar_index import JarCatalog


def _compiled_with_stdlib_all(source_text: str) -> str:
    with tempfile.TemporaryDirectory() as temporary_directory:
        root = Path(temporary_directory)
        database = root / "jars.db"
        _alias_catalog(database)
        source = root / "src" / "Host.py"
        source.parent.mkdir(parents=True)
        _ = source.write_text(source_text, encoding="utf-8")
        output = root / "Host.j"
        extra = list(Path("Py2APK/stdlib").rglob("*.py"))
        project = index_project_types(root / "src", extra)
        catalog = JarCatalog(database)
        try:
            compile_py2j(source, output, catalog, project)
        finally:
            catalog.close()
        parts = [output.read_text(encoding="utf-8")]
        parts.extend(
            path.read_text(encoding="utf-8")
            for path in sorted(output.parent.glob("*.j"))
            if path != output
        )
        return "\n".join(parts)


class FunctionImportTests(unittest.TestCase):
    def test_function_and_method_imports_compile(self) -> None:
        cases: tuple[tuple[str, str, tuple[str, ...]], ...] = (
            (
                "import_in_if_branch",
                "\n".join(
                    (
                        "def wait_if(flag: bool) -> None:",
                        "    if flag:",
                        "        import time",
                        "        time.sleep(1)",
                        "",
                    )
                ),
                ("invokestatic time/sleep(I)V",),
            ),
            (
                "alias_and_multi_from_import",
                "\n".join(
                    (
                        "def calc(x: float) -> float:",
                        "    import math as m",
                        "    from math import sqrt as root, floor",
                        "    return float(root(m.fabs(x))) + float(floor(x))",
                        "",
                    )
                ),
                (
                    "invokestatic java/lang/Math/floor(D)D",
                    "invokestatic java/lang/Math/sqrt(D)D",
                    "invokestatic java/lang/Math/abs(D)D",
                ),
            ),
            (
                "class_method_and_constructor_imports",
                "\n".join(
                    (
                        "class Worker:",
                        "    delay: int",
                        "",
                        "    def __init__(self, delay: int) -> None:",
                        "        from time import sleep as pause",
                        "        self.delay = delay",
                        "        pause(delay)",
                        "",
                        "    def run(self) -> None:",
                        "        import time",
                        "        time.sleep(self.delay)",
                        "",
                    )
                ),
                ("invokestatic time/sleep(I)V",),
            ),
            (
                "nested_try_block_import",
                "\n".join(
                    (
                        "from java.lang import RuntimeException",
                        "",
                        "def safe_wait() -> None:",
                        "    try:",
                        "        import time",
                        "        time.sleep(1)",
                        "    except RuntimeException:",
                        "        pass",
                        "",
                    )
                ),
                ("invokestatic time/sleep(I)V",),
            ),
            (
                "nested_with_block_import",
                "\n".join(
                    (
                        "from contextlib import nullcontext",
                        "from java.lang import Object",
                        "",
                        "def scoped_wait(item: Object) -> None:",
                        "    with nullcontext(item):",
                        "        import time",
                        "        time.sleep(1)",
                        "",
                    )
                ),
                ("invokestatic time/sleep(I)V",),
            ),
            (
                "nested_loop_imports",
                "\n".join(
                    (
                        "def loop_wait(n: int) -> None:",
                        "    i: int = 0",
                        "    while i < n:",
                        "        for _ in range(1):",
                        "            import time",
                        "            time.sleep(1)",
                        "        i = i + 1",
                        "",
                    )
                ),
                ("invokestatic time/sleep(I)V",),
            ),
            (
                "generator_import",
                "\n".join(
                    (
                        "from collections.abc import Iterator",
                        "",
                        "def ticks() -> Iterator[int]:",
                        "    import time",
                        "    time.sleep(1)",
                        "    yield 1",
                        "",
                    )
                ),
                ("invokestatic time/sleep(I)V",),
            ),
            (
                "contextmanager_import",
                "\n".join(
                    (
                        "from contextlib import contextmanager",
                        "",
                        "@contextmanager",
                        "def paused() -> int:",
                        "    import time",
                        "    time.sleep(1)",
                        "    yield 1",
                        "",
                    )
                ),
                ("invokestatic time/sleep(I)V",),
            ),
        )
        for name, source, expected in cases:
            with self.subTest(case=name):
                jasmin = _compiled_with_stdlib_all(source)
                for fragment in expected:
                    self.assertIn(fragment, jasmin)

    def test_function_imports_rejected(self) -> None:
        cases: tuple[tuple[str, str, str], ...] = (
            (
                "wildcard_import",
                "\n".join(
                    (
                        "def bad() -> None:",
                        "    from time import *",
                        "",
                    )
                ),
                "wildcard imports are unsupported",
            ),
            (
                "relative_import_without_module",
                "\n".join(
                    (
                        "def bad() -> None:",
                        "    from . import helper",
                        "",
                    )
                ),
                "only same-package relative imports are supported",
            ),
            (
                "parent_relative_import",
                "\n".join(
                    (
                        "def bad() -> None:",
                        "    from ..pkg import fn",
                        "",
                    )
                ),
                "only same-package relative imports are supported",
            ),
            (
                "unknown_module",
                "\n".join(
                    (
                        "def bad() -> None:",
                        "    import no_such_module_xyz",
                        "",
                    )
                ),
                "no_such_module_xyz",
            ),
            (
                "unknown_member",
                "\n".join(
                    (
                        "def bad() -> None:",
                        "    from time import no_such_fn",
                        "",
                    )
                ),
                "no_such_fn",
            ),
        )
        for name, source, pattern in cases:
            with (
                self.subTest(case=name),
                self.assertRaisesRegex(JasminCompilerError, pattern),
            ):
                _ = _compiled_with_stdlib(source)

    def test_compile_project_closure_discovers_function_only_import(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            src = root / "src"
            src.mkdir()
            _ = (src / "main.py").write_text(
                "\n".join(
                    (
                        "def wait_if(flag: bool) -> None:",
                        "    if flag:",
                        "        import time",
                        "        time.sleep(1)",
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
            main_j = out / "main.j"
            time_j = out / "time.j"
            self.assertTrue(main_j.is_file())
            self.assertTrue(time_j.is_file())
            self.assertIn("invokestatic time/sleep(I)V", main_j.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
