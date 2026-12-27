"""Run each program of ``tests/idioms`` on the JVM, and compare with CPython.

Each file is plain Python. One project holds all of them, so there is one
compile and one JVM run.
"""

from __future__ import annotations

import gc
import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from _compile_helpers import _compiled_with_stdlib, _find_jvm_tools
from test_templates_compile import create_template

from Py2APK.cli_compile import compile_project
from Py2APK.compiler_j import JasminCompilerError

_IDIOMS = Path(__file__).parent / "idioms"
_MARK = "### "

_REJECTED = (
    ("a, *b, *c = [1, 2, 3]", "only one target can have a star"),
    ("a, b = 1, 2, 3", "assignment unpack length does not match"),
    ("xs = [1]\n    ys = divmod(*xs, *xs)", "how many arguments the star gives"),
)


def _main_program(names: list[str]) -> str:
    imports = [f"from {name}.app import main as run_{name}" for name in names]
    calls = [f"    print('{_MARK}{name}')\n    run_{name}(args)" for name in names]
    return "\n".join((*imports, "def main(args: list[str]) -> None:", *calls)) + "\n"


def _sections(text: str) -> dict[str, str]:
    found = {}
    for part in text.split(_MARK)[1:]:
        name, _, body = part.partition("\n")
        found[name] = body
    return found


class PythonicTypeTests(unittest.TestCase):
    maxDiff = None

    def test_each_idiom_prints_what_cpython_prints(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin, _javac, java = tools
        names = sorted(path.stem for path in _IDIOMS.glob("*.py"))
        self.assertGreater(len(names), 50)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "app"
            create_template(self, "blank", root)
            source = root / "src"
            for old in source.rglob("*.py"):
                old.unlink()
            for name in names:
                (source / name).mkdir()
                text = (_IDIOMS / f"{name}.py").read_text(encoding="utf-8")
                _ = (source / name / "app.py").write_text(text, encoding="utf-8")
            _ = (source / "Main.py").write_text(_main_program(names), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(output):
                status = compile_project(root)
            self.assertEqual(status, 0, output.getvalue())
            classes = root / "classes"
            files = map(str, (root / ".py2apk" / "j").rglob("*.j"))
            _ = subprocess.run(  # noqa: S603
                [java, "-jar", str(jasmin), "-d", str(classes), *files],
                check=True,
                capture_output=True,
            )
            ran = subprocess.run(  # noqa: S603
                [java, "-Xverify:all", "-cp", str(classes), "Main"],
                check=False,
                capture_output=True,
                text=True,
            )
            code = f"import sys; sys.path.insert(0, {str(source)!r})\n"
            python = subprocess.run(  # noqa: S603
                [sys.executable, "-W", "ignore", "-c", code + "import Main; Main.main([])"],
                check=True,
                capture_output=True,
                text=True,
            )
        wanted, printed = _sections(python.stdout), _sections(ran.stdout)
        for name in names:
            with self.subTest(idiom=name):
                self.assertEqual(printed.get(name), wanted[name], ran.stderr)
        self.assertEqual(ran.returncode, 0, ran.stderr)

    def test_unclear_code_has_a_clear_error(self) -> None:
        for body, message in _REJECTED:
            source = f"def main(args: list[str]) -> None:\n    {body}\n"
            with (
                self.subTest(body=body),
                self.assertRaises(JasminCompilerError) as raised,
            ):
                _ = _compiled_with_stdlib(source)
            self.assertIn(message, str(raised.exception))


class SequenceOrderingDeterminismTests(unittest.TestCase):
    def test_sequence_ordering_wanted_items_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "app"
            create_template(self, "blank", root)
            source = root / "src"
            for old in source.rglob("*.py"):
                old.unlink()
            _ = (source / "sequence_ordering.py").write_text(
                (_IDIOMS / "sequence_ordering.py").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            jroot = root / ".py2apk" / "j"
            first: dict[str, str] | None = None
            for _ in range(10):
                gc.collect()
                for old_j in jroot.rglob("*.j"):
                    old_j.unlink()
                output = io.StringIO()
                with redirect_stdout(output), redirect_stderr(output):
                    status = compile_project(root)
                self.assertEqual(status, 0, output.getvalue())
                current = {
                    p.relative_to(jroot).as_posix(): p.read_text(encoding="utf-8")
                    for p in sorted(jroot.rglob("*.j"))
                }
                if first is None:
                    first = current
                else:
                    self.assertEqual(current, first)


if __name__ == "__main__":
    unittest.main()
